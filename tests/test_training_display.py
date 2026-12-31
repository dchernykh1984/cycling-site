"""How a member likes Training shown (issue #813, FR-712-074), kept in their account."""

import uuid

import pytest

from accounts.models import User
from training import display

API = "/api/v1/training/display"


def _member(name="rider"):
    return User.objects.create_user(username=name, email=f"{name}@example.com", password="x", api_token=uuid.uuid4())


def _patch(client, member, **chosen):
    headers = {"Authorization": f"Bearer {member.api_token}", "Accept-Language": "en"}
    return client.patch(API, chosen, content_type="application/json", headers=headers)


@pytest.mark.django_db
def test_three_months_until_chosen_and_each_choice_kept_beside_the_others(client):
    member, other = _member(), _member("other")
    headers = {"HTTP_AUTHORIZATION": f"Bearer {member.api_token}"}
    assert client.get(API, **headers).json() == display.DEFAULTS and display.DEFAULTS["period"] == "quarter"
    assert _patch(client, member, period="year").json()["period"] == "year"
    assert _patch(client, member, curves="surface", turn=40, tilt=60).status_code == 200
    assert _patch(client, member, hidden_years=[2024], folds={"volume_table": False}).status_code == 200
    assert _patch(client, member, folds={"uncounted": True}).status_code == 200  # another page's
    kept = client.get(API, **headers).json()
    assert kept == {
        **display.DEFAULTS, "period": "year", "curves": "surface", "turn": 40, "tilt": 60, "hidden_years": [2024],
        "folds": {**display.DEFAULTS["folds"], "volume_table": False, "uncounted": True},
    }  # fmt: skip
    assert display.kept(User.objects.get(pk=other.pk)) == display.DEFAULTS


@pytest.mark.django_db
def test_a_period_of_one_s_own_keeps_both_its_days(client):
    member = _member()
    refused = _patch(client, member, period="custom")
    assert refused.status_code == 422 and "first and its last day" in refused.json()["detail"]
    assert _patch(client, member, period="custom", since="2026-05-01").status_code == 422
    backwards = _patch(client, member, period="custom", since="2026-06-01", until="2026-05-01")
    assert backwards.status_code == 422 and "ends before it begins" in backwards.json()["detail"]
    assert display.kept(User.objects.get(pk=member.pk)) == display.DEFAULTS  # nothing of a refused choice is kept
    kept = _patch(client, member, period="custom", since="2026-05-01", until="2026-05-01").json()
    assert (kept["since"], kept["until"]) == ("2026-05-01", "2026-05-01")
    # another period chosen: the days stay for the next time
    assert _patch(client, member, period="all").json()["since"] == "2026-05-01"
    assert _patch(client, member, period="custom").status_code == 200
    # one of its days taken away from it
    assert _patch(client, member, since=None).status_code == 422


@pytest.mark.django_db
def test_two_tabs_each_changing_one_of_the_days_cannot_turn_the_period_round(client, monkeypatch):
    member = _member()
    assert _patch(client, member, period="custom", since="2026-05-01", until="2026-05-31").status_code == 200
    keep, others = display.keep, [{"until": "2026-05-10"}]

    def after_the_other_tab(user, chosen):
        for its in others:
            keep(User.objects.get(pk=user.pk), its)
        return keep(user, chosen)

    monkeypatch.setattr(display, "keep", after_the_other_tab)
    assert _patch(client, member, since="2026-05-20").status_code == 422
    kept = display.kept(User.objects.get(pk=member.pk))
    assert kept["since"] <= kept["until"]


@pytest.mark.django_db
def test_nonsense_is_refused(client):
    member = _member()
    for chosen in (
        {"period": "decade"}, {"period": None}, {"curves": "pie"}, {"turn": 360}, {"turn": -1}, {"tilt": 90},
        {"tilt": 0}, {"hidden_years": [1]}, {"hidden_years": None}, {"folds": {"weekly": True}}, {"since": "soon"},
        {"hidden_years": [2020] * 101}, {"folds": {"ftp_table": "half"}}, {"folds": None},
    ):  # fmt: skip
        assert _patch(client, member, **chosen).status_code == 422, chosen
    assert display.kept(User.objects.get(pk=member.pk)) == display.DEFAULTS
