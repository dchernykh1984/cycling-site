"""A submission's pages and the refusal of a second review speak the reader's language (audit, 2026-12-24)."""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse
from django.utils.translation import override

from knowledge.models import DraftSubmission

pytestmark = pytest.mark.django_db

ENGLISH = ("Pending", "Approved", "Cannot", "already", "Knowledge article")


@pytest.mark.parametrize("language", ["ru", "kk"])
@pytest.mark.parametrize("kind", ["news", "knowledge"])
def test_a_submission_s_page_and_a_second_review_speak_the_page_s_language(kind, language):
    owner = get_user_model().objects.create_user("owner", "o@example.com", "pw", role="owner")
    kinds = DraftSubmission.SubmissionType
    sent = DraftSubmission.objects.create(
        author=owner,
        submission_type=kinds.NEWS if kind == "news" else kinds.KNOWLEDGE_ARTICLE,
        locale="ru",
        title="T",
        body="B",
    )
    reader = Client()
    reader.force_login(owner)
    with override(language):
        page, approve = (reverse(f"{kind}_submission_{what}", args=[sent.pk]) for what in ("detail", "approve"))
    seen = [reader.get(page), reader.post(approve, follow=True), reader.post(approve, follow=True), reader.get(page)]
    for number, answer in enumerate(seen):
        text = answer.content.decode()
        main = text[text.index("<main") : text.index("</main>")] if "<main" in text else text
        assert [word for word in ENGLISH if word in main] == [], number
    sent.refresh_from_db()
    assert sent.status == DraftSubmission.Status.APPROVED
