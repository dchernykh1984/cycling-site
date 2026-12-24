"""E2E for the on-site Quill editor of news articles (the shared rich_text_editor partial).

Real-browser coverage that the add/edit forms wire the shared editor (data-target/data-init,
hidden-tab sync) and round-trip the body into a saved NewsArticle. Mirrors the knowledge editor
tests; the body is set through the editor DOM and submitted in one synchronous step so the
MutationObserver revert race can't flake it on webkit.
"""

import pytest
from playwright.sync_api import Page, expect

from news.models import NewsArticle
from tests.e2e.conftest import inject_session


@pytest.mark.django_db(transaction=True)
def test_news_create_round_trips_body(page: Page, live_server, superuser):
    inject_session(page, live_server, superuser)
    page.goto(f"{live_server.url}/ru/news/articles/create/")  # published_at is pre-filled by the view
    page.fill("#id_title_ru", "E2E News Article")
    expect(page.locator("#quill-ru .ql-editor")).to_have_count(1)
    page.evaluate(
        """() => {
          document.querySelector('#quill-ru .ql-editor').innerHTML = '<p>News body in browser</p>';
          document.getElementById('id_title_ru').form.requestSubmit();
        }"""
    )
    # Wait for the post-save redirect (networkidle can settle before the POST round-trips on CI).
    page.wait_for_url(lambda url: "/articles/create/" not in url)

    article = NewsArticle.objects.get(title_ru="E2E News Article")
    assert "News body in browser" in article.body_ru

    # And it renders on the public detail page.
    page.goto(f"{live_server.url}/ru/news/articles/{article.pk}/")
    expect(page.get_by_text("News body in browser")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_news_edit_round_trips_body(page: Page, live_server, superuser):
    article = NewsArticle.objects.create(title_ru="Editable News", body_ru="<p>Old body</p>")
    inject_session(page, live_server, superuser)
    page.goto(f"{live_server.url}/ru/news/articles/{article.pk}/edit/")
    expect(page.locator("#quill-ru .ql-editor")).to_contain_text("Old body")

    # Full innerHTML replace (old + new), then submit, in one synchronous step: the same pattern
    # the create test uses and which is reliable across engines. insertAdjacentHTML on a populated
    # Quill flaked on firefox (the appended node was lost before submit serialised the form).
    page.evaluate(
        """() => {
          const ed = document.querySelector('#quill-ru .ql-editor');
          ed.innerHTML = ed.innerHTML + '<p>added in edit</p>';
          document.getElementById('id_title_ru').form.requestSubmit();
        }"""
    )
    # Wait for the post-save redirect (networkidle can settle before the POST round-trips on CI).
    page.wait_for_url(lambda url: "/edit/" not in url)

    article.refresh_from_db()
    assert "added in edit" in article.body_ru
    assert "Old body" in article.body_ru  # the prefilled body survived the edit round-trip


@pytest.mark.django_db(transaction=True)
def test_a_change_undone_after_a_stopped_save_is_not_saved(page: Page, live_server, superuser):
    # the Kazakh text's table stopped the save; the Russian text, put back by hand, was saved as it had been changed
    article = NewsArticle.objects.create(
        title_ru="Two texts", body_ru="<p>First</p>", body_kk="<table><tbody><tr><td>Cell</td></tr></tbody></table>"
    )
    article.refresh_from_db()
    before = (article.body_ru, article.body_kk)
    page.on("dialog", lambda dialog: dialog.dismiss())
    inject_session(page, live_server, superuser)
    page.goto(f"{live_server.url}/ru/news/articles/{article.pk}/edit/")
    expect(page.locator("#quill-ru .ql-editor")).to_contain_text("First")
    expect(page.locator("#quill-kk .ql-editor")).to_have_count(1)
    page.evaluate(
        """() => {
          const texts = ['ru', 'kk'].map(lang => document.querySelector(`#quill-${lang} .ql-editor`));
          const were = texts.map(text => text.innerHTML);
          const save = () => document.getElementById('id_title_ru').form.requestSubmit();
          texts.forEach(text => { text.innerHTML += '<p>slip</p>'; });
          save();
          texts.forEach((text, i) => { text.innerHTML = were[i]; });
          save();
        }"""
    )
    page.wait_for_url(lambda url: "/edit/" not in url)
    article.refresh_from_db()
    assert (article.body_ru, article.body_kk) == before


@pytest.mark.django_db(transaction=True)
def test_server_error_opens_the_errored_locale_tab(page: Page, live_server, superuser):
    inject_session(page, live_server, superuser)
    page.goto(f"{live_server.url}/ru/news/articles/create/")
    page.fill("#id_title_ru", "Valid RU title")
    # Drop the maxlength attribute and set an over-limit KK title, so the server (not the browser)
    # rejects it and the error lands in the KK tab; then submit in the same step.
    page.evaluate(
        """() => {
          const el = document.getElementById('id_title_kk');
          el.removeAttribute('maxlength');
          el.value = 'k'.repeat(256);
          document.getElementById('article-form').requestSubmit();
        }"""
    )
    page.wait_for_load_state("networkidle")

    # On re-render the KK tab is auto-opened so its error is visible, not stuck behind the RU tab.
    expect(page.locator("#pane-kk")).to_be_visible()
    expect(page.locator("#pane-kk .text-danger")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_news_submit_form_round_trips_body_via_quill(page: Page, live_server, organizer):
    # The participant /news/submit/ form has its own Quill -> hidden #id_body wiring; verify the
    # body reaches the DraftSubmission through the real editor (not just a direct Django POST).
    from knowledge.models import DraftSubmission

    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/news/submit/")
    page.fill("#id_title", "Reader Story")
    # Wait for the editor to initialise before scripting it.
    expect(page.locator("#quill-body .ql-editor")).to_have_count(1)
    # Drive the editor through Quill's own API and submit WITHOUT touching #id_body, so the test
    # actually exercises the shared editor's submit-listener (it copies quill.root.innerHTML into
    # the hidden field). Going through the Quill API keeps its model in sync, avoiding the
    # MutationObserver revert race that a raw DOM write hit on mobile webkit.
    page.evaluate(
        """() => {
          const quill = Quill.find(document.querySelector('#quill-body'));
          quill.setText('From the reader');
          document.getElementById('id_title').form.requestSubmit();
        }"""
    )
    # Wait for the post-save redirect (networkidle can settle before the POST round-trips on CI).
    page.wait_for_url(lambda url: "/ru/news/submit/" not in url)

    sub = DraftSubmission.objects.get(title="Reader Story")
    assert "From the reader" in sub.body
