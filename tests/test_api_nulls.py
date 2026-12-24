"""A patch's null for a text or a mark the site keeps no null for is refused, and nothing is changed."""

import uuid

import pytest
from django.utils import translation

from accounts.models import User
from calendar_app.models import Competition
from knowledge.models import DraftSubmission, KnowledgeArticle
from locations.models import Location

pytestmark = pytest.mark.django_db
TEXTS = ("ru", "kk", "en")


def _own_texts(field: str) -> dict:
    return {f"{field}_{language}": f"{field} {language}" for language in TEXTS}


def _row(made) -> dict:
    with translation.override("ru"):  # a request leaves its language behind, and a text's own column reads in it
        return type(made).objects.filter(pk=made.pk).values().get()


@pytest.mark.parametrize(
    ("kind", "field"),
    [
        ("competitions", "title"),
        ("competitions", "description"),
        ("competitions", "preview_text"),
        ("locations", "name"),
        ("locations", "is_hidden"),
        ("knowledge", "body"),
        ("knowledge", "category"),
        ("knowledge", "is_hidden"),
    ],
)
@pytest.mark.parametrize("language", TEXTS)
def test_a_null_is_refused_and_every_language_keeps_its_own_words(client, kind, field, language):
    """An event's or a place's null put the first language's words over those of the language asked in."""
    token = uuid.uuid4()
    User.objects.create_user(username="nulls", password="x", role=User.Role.ADMIN, api_token=token)
    made: Competition | Location | KnowledgeArticle
    if kind == "competitions":
        made = Competition.objects.create(
            **_own_texts("title"),
            **_own_texts("description"),
            **_own_texts("preview_text"),
            date_start="2030-05-01",
            status=Competition.Status.APPROVED,
        )
    elif kind == "locations":
        made = Location.add_root(**_own_texts("name"))
    else:
        made = KnowledgeArticle.objects.create(title="T", locale="ru", body="<p>B</p>", category="C")
    before = _row(made)
    answer = client.patch(
        f"/api/v1/{kind}/{made.pk}",
        {field: None},
        content_type="application/json",
        headers={"Authorization": f"Bearer {token}", "Accept-Language": language},
    )
    assert (answer.status_code, answer.json()["detail"]) == (422, f"{field} cannot be null")
    assert _row(made) == before


@pytest.mark.parametrize("field", ["title", "body", "category"])
def test_a_draft_s_null_is_refused_too(client, field):
    author = User.objects.create_user(username="drafts", password="x", api_token=uuid.uuid4())
    draft = DraftSubmission.objects.create(
        author=author,
        submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
        locale="ru",
        title="T",
        body="<p>B</p>",
        category="C",
    )
    before = _row(draft)
    answer = client.patch(
        f"/api/v1/knowledge/drafts/{draft.pk}",
        {field: None},
        content_type="application/json",
        headers={"Authorization": f"Bearer {author.api_token}"},
    )
    assert (answer.status_code, answer.json()["detail"]) == (422, f"{field} cannot be null")
    assert _row(draft) == before
