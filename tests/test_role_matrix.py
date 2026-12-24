"""What each kind of visitor may do, as the site answers: the table every role check is held to.

Each probe asks the site one question its role rules decide -- a page's status, a flag in a page's
context, a field of a form, an answer of the API -- as a visitor, a guest (an address not confirmed
yet), a participant, an organizer, an admin, the owner, and a superuser whose role was never set (one
``createsuperuser`` makes). The answers are pinned, so that a change to where or how roles are
compared shows here at once.

An answer is a status ("403"), flags ("yn": the first yes, the second no), or both ("200:y"); "-" is a
question with no answer for that visitor, such as the flags of a page they cannot open.
"""

import datetime
import uuid
from dataclasses import dataclass
from typing import Any

from django.contrib import admin
from django.contrib.auth.models import AnonymousUser
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation

from accounts import roles
from accounts.access import needs_email_confirmation
from accounts.admin import UserAdmin
from accounts.models import User
from calendar_app.models import Competition, CompetitionReport
from calendar_app.visibility import can_open, can_review, can_see, listed_for, manages
from cycling_site.context_processors import moderation_tasks
from knowledge.models import DraftSubmission, KnowledgeArticle, KnowledgeIndexPage
from locations.models import Location, LocationsMapPage
from news.models import NewsArticle, NewsIndexPage, NewsPage
from protocols.models import Protocol
from stats.counting import is_team
from tracking.models import EventTracking
from trainer.models import GroupRide, LiveRider
from training.models import ReadyWorkout

KINDS = ("visitor", "guest", "participant", "organizer", "admin", "owner", "superuser")

# fmt: off
EVENTS = {
    #                                visitor guest particip. organizer admin   owner   superuser
    "submit page":                  "302     302   200       200       200     200     200",
    # the organizer's fields, the top-event mark, the assistant
    "submit page offers":           "-       -     nnn       yny       yyy     yyy     yyy",
    # and whether it lists places awaiting review
    "moderation page":              "302     403   403       200:n     200:y   200:y   200:y",
    # and whether it offers to approve or reject
    "another's pending event":      "404     404   404       200:y     200:y   200:y   200:y",
    # comment, report, moderate, the reports, the moderation history
    "public event offers":          "nnnnn   nnnnn yynnn     yynnn     yynyy   yynyy   yynyy",
    "list: moderation link":        "n       n     n         y         y       y       y",
    "edit another's event":         "302     403   403       403       200     200     200",
    "another's protocol sections":  "302     403   403       403       200     200     200",
    "edit own event: organizer's":  "-       n     n         y         y       y       y",
    # its FinishProtocolGenerator config, the token in it (protocols.fpg)
    "own event: timing config":     "-       403   403       200       200     200     200",
    # manages a public event, reviews and opens a pending one, sees and lists a hidden one
    "event visibility":             "nnnnn   nnnnn nnnnn     nyynn     yyyyy   yyyyy   yyyyy",
    "moderation banner":            "n       n     n         y         y       y       y",
    # the repeat card of someone else's public event (calendar_app.repeat), and whether its copy is published at once
    "repeat another's event":       "302     302   200:n     200:n     200:y   200:y   200:y",
    # timing by tracks' settings page (issue #447): its event's editors -- its author whatever their role, or a manager
    "own event: tracking settings": "-       200   200       200       200     200     200",
    "another's tracking settings":  "302     403   403       403       200     200     200",
    # once its last day is gone, its riders' protocols and photos stay: an admin's alone (specs/716)
    "delete own event that is over": "-      403   403       403       302     302     302",
}

EVENTS_API = {
    #                                visitor guest particip. organizer admin   owner   superuser
    # and whether the new event is approved or waits for review
    "create":                       "401     403   403       201:pend  201:appr 201:appr 403",
    "own event: top":               "-       403   403       403       200     200     200",
    "own event: hidden":            "-       403   403       403       200     200     200",
    "another's pending event":      "404     404   404       404       200     200     200",
    "another's protocol sections":  "401     404   404       404       200     200     200",
    # read by its managers and the people it lets in, as its protocol pages are
    "invite-only protocols":        "404     404   404       404       200     200     200",
    # the ride its page opens, in the trainer's lobby: its managers' and the people it lets in, as the event is
    "invite-only event's ride":     "401     -     -         -         listed  listed  listed",
    "own event: timing config":     "-       403   403       200       200     200     200",
    # a race with protocols in the virtual ride (specs/495-virtual-race): its event's organizer, or an admin for any
    "race for own event":           "401     403   403       201       201     201     201",
    "race for another's event":     "401     403   403       403       201     201     201",
    # a copy of someone else's public event: it waits for review unless its maker may edit the original
    "repeat another's event":       "401     403   201:pend  201:pend  201:appr 201:appr 201:appr",
    # timing by tracks (issue #447): the settings, and the riders of an event that shows them to its editors alone
    "another's tracking settings":  "401     404   404       404       200     200     200",
    "another's riders, editors'":   "404     404   404       404       200     200     200",
    "delete own event that is over": "-      403   403       403       204     204     204",
    # whom a member riding on the virtual ride may watch through their eyes (specs/715-watching-riders): a free rider
    # beside them an admin and up, a rider of the ride their own event holds its author
    "watch a free rider":           "401     n     n         n         y       y       y",
    "watch own event's rider":      "401     y     y         y         y       y       y",
}

NEWS_AND_KNOWLEDGE = {
    #                                visitor guest particip. organizer admin   owner   superuser
    "news list: add":               "n       n     n         n         y       y       y",
    "news create page":             "302     403   403       403       200     200     200",
    "hidden news item":             "404     404   404       404       200     200     200",
    "news item: comment":           "n       n     y         y         y       y       y",
    # comment, delete comments
    "news page offers":             "nn      nn    yn        yn        yy      yy      ny",
    "API hidden news":              "404     404   404       404       200     200     200",
    "API news cover: remove":       "401     403   403       403       204     204     204",
    # manage, add
    "knowledge index offers":       "nn      nn    ny        ny        yy      yy      yn",
    "knowledge article: comment":   "n       n     y         y         y       y       y",
    "API new draft":                "401     403   201       201       201     201     403",
    # and whether others' drafts are listed
    "API drafts":                   "401     200:n 200:n     200:n     200:y   200:y   200:y",
}

PLACES_HOME_ACCOUNTS = {
    #                                visitor guest particip. organizer admin   owner   superuser
    # manage, add
    "places map offers":            "nn      nn    ny        ny        yy      yy      yy",
    # and manage, propose a region or a city
    "add a place page":             "302     302   200:nn    200:ny    200:yy  200:yy  200:yy",
    # and whether the venue is approved or proposed
    "API new venue":                "401     403   201:prop  201:appr  201:appr 201:appr 201:appr",
    # and whether a hidden place is listed
    "API places":                   "200:n   200:n 200:n     200:n     200:y   200:y   200:y",
    "new album page":               "302     403   403       403       200     200     200",
    "home edit page":               "302     403   403       403       403     200     403",
    "home page: edit link":         "n       n     n         n         n       y       n",
    "API new home card":            "401     403   403       403       403     201     403",
    # the logos at the foot of every page: their page, and one added
    "partners page":                "302     403   403       403       403     200     403",
    "API new partner":              "401     403   403       403       403     201     403",
    # and its cards: contact the owners, appearance; and whether the address counts as confirmed
    "profile":                      "302     200:nnn 200:yyn 200:yyy   200:yyy 200:yyy 200:nnn",
    "needs email confirmation":     "n       y     n         n         n       n       n",
    # every ride the member saved on the virtual ride: an unconfirmed account is sent to confirm its address
    "virtual rides page":           "302     302   200       200       200     200     200",
    "user admin: privileges":       "n       n     n         n         n       y       y",
    "teams in the admin":           "n       n     n         n         y       y       y",
    # the site's own list of members holds the roles' rules; Wagtail's own Users section knows none of them
    "admin: the site's members":    "302     302   302       302       200     200     200",
    "admin: Wagtail's users":       "302     302   302       302       302     200     200",
    "API assistant on news":        "401     403   403       403       201     201     201",
    # keeping a fold of the cabinet, asked by token as every row here; a guest's session: test_cabinet_sections.py
    "API cabinet: fold a section":  "401     200   200       200       200     200     200",
}

PEOPLE_WITHOUT_ACCOUNTS = {
    #                                visitor guest particip. organizer admin   owner   superuser
    # how many people without accounts one may add (issue #438)
    "limit":                        "-       0     100       1000      any     any     any",
    # shown with the managing card, to whoever needs no address confirmed
    "profile: their card":          "302     200:n 200:y     200:y     200:y   200:y   200:y",
    "API: the word":                "401     403   204       204       204     204     204",
    # and whether a person is added once the word is given
    "API: add a person":            "401     403   200       200       200     200     200",
}

STATISTICS = {
    #                                visitor guest particip. organizer admin   owner   superuser
    "statistics page":              "302     403   403       403       403     200     200",
    "menu: statistics":             "n       n     n         n         n       y       y",
    "API statistics":               "401     403   403       403       403     200     200",
    # the pages they open are the team's work, counted apart from readers' visits
    "counted with the team":        "n       n     n         n         y       y       y",
}

SERVICE_ACCOUNTS = {
    #                                visitor guest particip. organizer admin   owner   superuser
    # the accounts the site's agents post through, which the organizers' ratings leave out (issue #436)
    "profile: their card":          "302     200:n 200:n     200:n     200:n   200:y   200:y",
    "banner: none marked yet":      "n       n     n         n         n       y       y",
    # an owner's 302 takes them back to the card
    "mark them":                    "302     403   403       403       403     302     302",
    "API: the list":                "401     403   403       403       403     200     200",
}

PARTICIPANTS_RATING = {
    #                                visitor guest particip. organizer admin   owner   superuser
    # the participants' rating (issue #436): everybody reads it; its groups and age groups are the admins'
    "rating page":                  "200     200   200       200       200     200     200",
    "API: the list":                "200     200   200       200       200     200     200",
    "API: its data":                "401     403   403       403       200     200     200",
    "admin: its data":              "302     302   302       302       200     200     200",
}

TRAINING = {
    #                                visitor guest particip. organizer admin   owner   superuser
    # Training (issue #712): a member's own, their mentor's too, nobody else's -- no role reads another member's;
    # the ready workouts every member reads and the owner changes; asked by token as every row here (a guest makes no
    # token: the profile's button waits for the address)
    # the page: a visitor signs in, a guest confirms the address first; another member's is a mentor's alone
    "Training page":                "302     302   200       200       200     200     200",
    "another member's Training":    "302     302   404       404       404     404     404",
    "API: my workouts":             "401     200   200       200       200     200     200",
    "API: another member's":        "401     404   404       404       404     404     404",
    "API: the ready workouts":      "401     200   200       200       200     200     200",
    "API: add a ready workout":     "401     403   403       403       403     201     201",
    "API: show a hidden one again": "401     403   403       403       403     204     204",
}
# fmt: on


def _yn(*flags) -> str:
    return "".join("y" if flag else "n" for flag in flags)


def _with(page, *flags) -> str:
    return f"200:{_yn(*flags)}" if page.status_code == 200 else str(page.status_code)


def _member(name: str, role: str) -> User:
    person = User.objects.create_user(username=name, email=f"{name}@example.com", password="pw", role=role)
    person.api_token = uuid.uuid4()
    person.save(update_fields=["api_token"])
    return person


@dataclass
class Visitor:
    user: Any  # a member, or AnonymousUser for a visitor
    browser: Client
    program: Client
    headers: dict

    def own_event(self, site) -> Competition:
        return Competition.objects.create(
            title_ru="Own",
            status=Competition.Status.APPROVED,
            date_start=site.public.date_start,
            location=site.venue,
            submitted_by=self.user,
        )

    def post_json(self, url, body):
        return self.program.post(url, body, content_type="application/json", **self.headers)


# -- events ------------------------------------------------------------------------------------------


def submit_page(site, v):
    return str(v.browser.get("/en/calendar/submit/").status_code)


def submit_page_offers(site, v):
    page = v.browser.get("/en/calendar/submit/")
    if page.status_code != 200:
        return "-"
    form = page.context["form"]
    return _yn(
        page.context["is_organizer_plus"], "is_top" in form.fields, 'id="assistant-toggle"' in page.content.decode()
    )


def moderation_page(site, v):
    page = v.browser.get("/en/calendar/moderate/")
    return _with(page, page.status_code == 200 and "pending_locations" in page.context)


def pending_event(site, v):
    page = v.browser.get(f"/en/calendar/{site.pending.pk}/")
    return _with(page, page.status_code == 200 and page.context["can_moderate"])


def public_event_offers(site, v):
    context = v.browser.get(f"/en/calendar/{site.public.pk}/").context
    return _yn(
        context["can_comment"],
        context["can_report"],
        context["can_moderate"],
        bool(context["open_reports"]),
        context["moderation_history"] is not None,
    )


def list_moderation_link(site, v):
    page = v.browser.get("/en/calendar/list/").content.decode()
    return _yn('href="/en/calendar/moderate/" class="btn btn-outline-warning' in page)


def _to_repeat(site) -> Competition:
    """Someone else's public event of its own for each visitor to repeat: the race another probe ties to
    ``site.public`` sends its repeat to the virtual ride page."""
    source = site.public
    return Competition.objects.create(
        title_ru=f"To repeat {Competition.objects.count()}",
        date_start=source.date_start,
        status=Competition.Status.APPROVED,
        submitted_by=source.submitted_by,
        location=source.location,
    )


def repeat_others_event(site, v):
    page = v.browser.get(f"/en/calendar/{_to_repeat(site).pk}/repeat/")
    return f"200:{_yn(page.context['publishes'])}" if page.status_code == 200 else str(page.status_code)


def edit_others_event(site, v):
    return str(v.browser.get(f"/en/calendar/{site.public.pk}/edit/").status_code)


def others_protocol_sections(site, v):
    return str(v.browser.get(f"/en/protocols/event/{site.public.pk}/sections/").status_code)


def edit_own_event(site, v):
    if not v.user.is_authenticated:
        return "-"
    page = v.browser.get(f"/en/calendar/{v.own_event(site).pk}/edit/")
    return _yn(page.context["is_organizer_plus"]) if page.status_code == 200 else str(page.status_code)


def own_timing_config(site, v):
    if not v.user.is_authenticated:
        return "-"
    event = v.own_event(site)
    Competition.objects.filter(pk=event.pk).update(registration_enabled=True)
    return str(v.browser.get(f"/en/calendar/{event.pk}/fpg-config/").status_code)


def own_tracking_settings(site, v):
    if not v.user.is_authenticated:
        return "-"
    return str(v.browser.get(f"/en/calendar/{v.own_event(site).pk}/tracking/").status_code)


def others_tracking_settings(site, v):
    return str(v.browser.get(f"/en/calendar/{site.public.pk}/tracking/").status_code)


def event_visibility(site, v):
    listed = listed_for(Competition.objects.filter(pk=site.hidden.pk), v.user).exists()
    return _yn(
        manages(v.user, site.public),
        can_review(v.user, site.pending),
        can_open(v.user, site.pending),
        can_see(v.user, site.hidden),
        listed,
    )


def moderation_banner(site, v):
    request = RequestFactory().get("/")
    request.user = v.user
    return _yn(moderation_tasks(request).get("moderation_tasks"))


def api_create(site, v):
    body = {"title": {"ru": "Made"}, "date_start": str(site.public.date_start), "location_id": site.venue.pk}
    answer = v.post_json("/api/v1/competitions/", body)
    if answer.status_code != 201:
        return str(answer.status_code)
    made = Competition.objects.get(pk=answer.json()["id"])
    return "201:appr" if made.status == Competition.Status.APPROVED else "201:pend"


def api_repeat_others_event(site, v):
    answer = v.post_json(f"/api/v1/competitions/{_to_repeat(site).pk}/repeat", {})
    if answer.status_code != 201:
        return str(answer.status_code)
    made = Competition.objects.get(pk=answer.json()["id"])
    return "201:appr" if made.status == Competition.Status.APPROVED else "201:pend"


def api_race_for(whose):
    def probe(site, v):
        event = v.own_event(site) if whose == "own" and v.user.is_authenticated else site.public
        # an event holds a race only when it registers its riders on the site (race.can_tie): the matrix asks who
        type(event).objects.filter(pk=event.pk).update(registration_enabled=True)
        # a day apart: one host's races start an hour apart at least
        start = timezone.now() + datetime.timedelta(days=1 if whose == "own" else 2)
        body = {"route": "center", "start_at": start.isoformat(), "competition_id": event.pk}
        return str(v.post_json("/api/v1/virtual-ride/groups", body).status_code)

    return probe


def _own_event_over(site, v) -> Competition:
    event = v.own_event(site)
    Competition.objects.filter(pk=event.pk).update(date_start=timezone.localdate() - datetime.timedelta(days=3))
    return event


def delete_own_event_over(site, v):
    if not v.user.is_authenticated:
        return "-"
    return str(v.browser.post(f"/en/calendar/{_own_event_over(site, v).pk}/delete/").status_code)


def api_delete_own_event_over(site, v):
    if not v.user.is_authenticated:
        return "-"
    return str(v.program.delete(f"/api/v1/competitions/{_own_event_over(site, v).pk}", **v.headers).status_code)


def api_own_event(field):
    def probe(site, v):
        if not v.user.is_authenticated:
            return "-"
        url = f"/api/v1/competitions/{v.own_event(site).pk}"
        return str(v.program.patch(url, {field: True}, content_type="application/json", **v.headers).status_code)

    return probe


def api_pending_event(site, v):
    return str(v.program.get(f"/api/v1/competitions/{site.pending.pk}", **v.headers).status_code)


def api_others_protocol_sections(site, v):
    url = f"/api/v1/protocols/competitions/{site.public.pk}/sections"
    return str(v.program.get(url, **v.headers).status_code)


def api_own_timing_config(site, v):
    if not v.user.is_authenticated:
        return "-"
    event = v.own_event(site)
    Competition.objects.filter(pk=event.pk).update(registration_enabled=True)
    return str(v.program.get(f"/api/v1/competitions/{event.pk}/fpg-config", **v.headers).status_code)


def api_others_tracking_settings(site, v):
    return str(v.program.get(f"/api/v1/competitions/{site.public.pk}/tracking/", **v.headers).status_code)


def api_others_riders(site, v):
    EventTracking.objects.get_or_create(competition=site.public, defaults={"enabled": True})
    return str(v.program.get(f"/api/v1/competitions/{site.public.pk}/tracking/positions", **v.headers).status_code)


def api_invite_only_ride(site, v):
    """Whether the lobby lists the ride an invite-only event's page opens (specs/716-invite-only-virtual-rides)."""
    answer = v.program.get("/api/v1/virtual-ride/groups", **v.headers)
    if answer.status_code != 200:
        return str(answer.status_code)
    return "listed" if site.invite_only_ride.pk in {g["id"] for g in answer.json()} else "-"


def api_watch(whose):
    """Whether a member riding free on the virtual ride may watch the rider beside them: a free rider, or a rider of a
    ride together the member's own event holds. Each ask on a route of its own: the riders of the asks before are not
    beside them."""

    def probe(site, v):
        route, now = f"watch-{uuid.uuid4().hex[:8]}", timezone.now()
        rider = _member(f"rider-{uuid.uuid4().hex[:8]}", User.Role.PARTICIPANT)
        ride = None
        if whose == "own event's" and v.user.is_authenticated:
            ride = GroupRide.objects.create(
                route=route, kind=GroupRide.Kind.RIDE, host=rider, start_at=now - datetime.timedelta(minutes=1)
            )
            ride.memberships.create(user=rider)
            Competition.objects.filter(pk=v.own_event(site).pk).update(virtual_ride=ride.pk)
        mode = LiveRider.Status.RIDE
        LiveRider.objects.create(user=rider, status=mode, route=route, mode="free", group=ride, updated_at=now)
        answer = v.post_json("/api/v1/virtual-ride/presence", {"status": mode, "route": route, "mode": "free"})
        if answer.status_code != 200:
            return str(answer.status_code)
        return _yn(*(r["watchable"] for r in answer.json()["riders"] if r["user_id"] == rider.pk))

    return probe


def api_invite_only_protocols(site, v):
    return str(v.program.get(f"/api/v1/protocols/?competition_id={site.invite_only.pk}", **v.headers).status_code)


# -- news and knowledge ------------------------------------------------------------------------------


def news_list_add(site, v):
    return _yn(v.browser.get("/en/news/").context["can_add"])


def news_create_page(site, v):
    return str(v.browser.get("/en/news/articles/create/").status_code)


def hidden_news(site, v):
    return str(v.browser.get(f"/en/news/articles/{site.hidden_news.pk}/").status_code)


def news_comment(site, v):
    return _yn(v.browser.get(f"/en/news/articles/{site.news.pk}/").context["can_comment"])


def news_page_offers(site, v):
    context = v.browser.get(site.news_page.url).context
    return _yn(context["can_comment"], context["user_can_delete_comment"])


def api_hidden_news(site, v):
    return str(v.program.get(f"/api/v1/news/{site.hidden_news.pk}", **v.headers).status_code)


def api_remove_news_cover(site, v):
    return str(v.program.delete(f"/api/v1/news/{site.news.pk}/hero-image", **v.headers).status_code)


def knowledge_index_offers(site, v):
    context = v.browser.get(site.knowledge.url).context
    return _yn(context["can_manage"], context["can_add"])


def knowledge_comment(site, v):
    return _yn(v.browser.get(f"{site.knowledge.url}{site.article.slug}/").context["can_comment"])


def api_new_draft(site, v):
    return str(
        v.post_json("/api/v1/knowledge/drafts/", {"title": "Draft", "body": "<p>Text</p>", "locale": "en"}).status_code
    )


def api_drafts(site, v):
    answer = v.program.get("/api/v1/knowledge/drafts/", **v.headers)
    if answer.status_code != 200:
        return str(answer.status_code)
    return f"200:{_yn(any(row['title'] == site.draft.title for row in answer.json()))}"


# -- places, the home page, accounts -----------------------------------------------------------------


def places_map_offers(site, v):
    context = v.browser.get(site.places_map.url).context
    return _yn(context["can_manage"], context["can_add"])


def add_place_page(site, v):
    page = v.browser.get("/en/locations/add/")
    if page.status_code != 200:
        return str(page.status_code)
    form = page.context["form"]
    return f"200:{_yn(form.can_manage, form.can_propose_place)}"


def api_new_venue(site, v):
    body = {"name": {"ru": f"Venue {v.user.pk}"}, "parent_id": site.city.pk, "lat": 43.25, "lng": 76.95}
    answer = v.post_json("/api/v1/locations/", body)
    if answer.status_code != 201:
        return str(answer.status_code)
    return "201:prop" if hasattr(Location.objects.get(pk=answer.json()["id"]), "proposal") else "201:appr"


def api_places(site, v):
    answer = v.program.get("/api/v1/locations/?include_hidden=true", **v.headers)

    def ids(nodes):
        for node in nodes:
            yield node["id"]
            yield from ids(node["children"])

    return f"{answer.status_code}:{_yn(site.catch_all.pk in set(ids(answer.json())))}"


def new_album_page(site, v):
    return str(v.browser.get("/en/gallery/albums/new/").status_code)


def home_edit_page(site, v):
    return str(v.browser.get("/en/home/edit/").status_code)


def home_edit_link(site, v):
    return _yn('href="/en/home/edit/"' in v.browser.get("/en/").content.decode())


def api_new_home_card(site, v):
    return str(v.post_json("/api/v1/home/cards/", {"title": {"ru": "Card"}}).status_code)


def partners_page(site, v):
    return str(v.browser.get("/en/home/partners/new/").status_code)


def api_new_partner(site, v):
    from tests.test_partners import _logo

    partner = {"url": "https://example.org/", "name_en": "Partner", "logo": _logo()}
    return str(v.program.post("/api/v1/home/partners/", partner, **v.headers).status_code)


def profile(site, v):
    page = v.browser.get("/en/accounts/profile/")
    if page.status_code != 200:
        return str(page.status_code)
    text = page.content.decode()
    # The contact card's button, and the skin's name, which the chooser shows on the profile alone.
    contact, appearance = 'id="contact-btn"' in text, 'class="skin-name"' in text
    return f"200:{_yn(contact, appearance, page.context['has_verified_email'])}"


def needs_confirmation(site, v):
    return _yn(needs_email_confirmation(v.user))


def virtual_rides_page(site, v):
    return str(v.browser.get("/en/accounts/profile/virtual-rides/").status_code)


def user_admin_privileges(site, v):
    request = RequestFactory().get("/")
    request.user = v.user
    return _yn("is_superuser" not in UserAdmin(User, admin.site).get_readonly_fields(request))


def teams_in_the_admin(site, v):
    return _yn(v.browser.get("/admin/snippets/registrations/team/").status_code == 200)


def admin_sites_members(site, v):
    return str(v.browser.get(reverse("wagtailsnippets_accounts_user:list")).status_code)


def admin_wagtails_users(site, v):
    return str(v.browser.get(reverse("wagtailusers_users:index")).status_code)


def api_assistant_on_news(site, v):
    return str(v.post_json("/api/v1/assistant/conversations", {"kind": "news"}).status_code)


def api_fold_a_section(site, v):
    body = {"open": False}
    return str(
        v.program.put("/api/v1/cabinet/sections/role", body, content_type="application/json", **v.headers).status_code
    )


# -- people without accounts -------------------------------------------------------------------------


def people_limit(site, v):
    if not v.user.is_authenticated:
        return "-"
    limit = roles.virtual_members_limit(v.user)
    return "any" if limit is None else str(limit)


def people_card(site, v):
    page = v.browser.get("/en/accounts/profile/")
    return _with(page, page.status_code == 200 and "virtual" in page.context)


def api_people_word(site, v):
    return str(v.post_json("/api/v1/virtual-members/consent", {}).status_code)


def api_add_person(site, v):
    v.post_json("/api/v1/virtual-members/consent", {})
    person = {"last_name": "Kim", "first_name": "Dana", "gender": "F", "birth_date": "2012-03-04"}
    return str(v.post_json("/api/v1/virtual-members/", {"people": [person]}).status_code)


# -- statistics --------------------------------------------------------------------------------------


def statistics_page(site, v):
    return str(v.browser.get("/en/stats/").status_code)


def statistics_menu(site, v):
    return _yn('href="/en/stats/"' in v.browser.get("/en/calendar/").content.decode())


def api_statistics(site, v):
    return str(v.program.get("/api/v1/stats/", **v.headers).status_code)


def counted_with_the_team(site, v):
    return _yn(is_team(v.user))


# -- service accounts --------------------------------------------------------------------------------


def service_accounts_card(site, v):
    page = v.browser.get("/en/accounts/profile/")
    return _with(page, page.status_code == 200 and page.context.get("service_accounts") is not None)


def service_account_banner(site, v):
    return _yn("service-account-missing" in v.browser.get("/en/calendar/").content.decode())


def mark_service_accounts(site, v):
    # Nothing ticked: the answer tells who may mark, and nobody gets marked for the probes after it
    return str(v.browser.post("/en/accounts/service-accounts/", {}).status_code)


def api_service_accounts(site, v):
    return str(v.program.get("/api/v1/service-accounts/", **v.headers).status_code)


# -- the participants' rating ------------------------------------------------------------------------


def participants_rating_page(site, v):
    return str(v.browser.get("/en/ratings/participants/").status_code)


def api_participants_rating(site, v):
    return str(v.program.get("/api/v1/ratings/participants", **v.headers).status_code)


def api_rating_data(site, v):
    return str(v.program.get("/api/v1/ratings/config", **v.headers).status_code)


def training_page(site, v):
    return str(v.browser.get("/en/training/").status_code)


def another_member_s_training_page(site, v):
    return str(v.browser.get(f"/en/training/?member={site.author.pk}").status_code)


def api_my_workouts(site, v):
    return str(v.program.get("/api/v1/training/workouts", **v.headers).status_code)


def api_another_member_s_workouts(site, v):
    return str(v.program.get(f"/api/v1/training/workouts?member={site.author.pk}", **v.headers).status_code)


def api_ready_workouts(site, v):
    return str(v.program.get("/api/v1/training/ready", **v.headers).status_code)


def api_add_ready_workout(site, v):
    body = {"group": "base", "name": {"ru": "R", "kk": "K", "en": "E"}, "steps": [{"kind": "free", "min": 5}]}
    return str(v.program.post("/api/v1/training/ready", body, content_type="application/json", **v.headers).status_code)


def api_show_a_hidden_ready_workout(site, v):
    ready = ReadyWorkout.objects.create(group="base", name="R", steps=[{"kind": "free", "min": 5}], active=False)
    return str(v.post_json(f"/api/v1/training/ready/{ready.pk}/show", {}).status_code)


def admin_rating_data(site, v):
    return str(v.browser.get(reverse("wagtailsnippets_ratings_agegroup:list")).status_code)


@override_settings(ASSISTANT_LLM_API_KEY="sk-test")
class RoleMatrixTests(TestCase):
    people: dict[str, User]

    @classmethod
    def setUpTestData(cls):
        cls.people = {kind: _member(kind, kind) for kind in ("guest", "participant", "organizer", "admin", "owner")}
        root = User.objects.create_superuser("root", "root@example.com", "pw")
        root.api_token = uuid.uuid4()
        root.save(update_fields=["api_token"])
        cls.people["superuser"] = root
        author = cls.author = _member("author", User.Role.ORGANIZER)

        country = Location.add_root(name_ru="Testland", name_kk="Testland", name_en="Testland")
        region = country.add_child(name_ru="Test Region", name_en="Test Region")
        cls.city = region.add_child(name_ru="Testville", name_en="Testville", lat=43.24, lng=76.89)
        cls.catch_all = cls.city.add_child(name_ru="Other location", name_en="Other location", is_hidden=True)
        cls.venue = cls.city.add_child(name_ru="Shop", name_en="Shop", lat=43.2389, lng=76.9453)

        start = timezone.localdate() + datetime.timedelta(days=10)
        event = {"date_start": start, "location": cls.venue, "submitted_by": author}
        cls.public = Competition.objects.create(title_ru="Public", status=Competition.Status.APPROVED, **event)
        cls.pending = Competition.objects.create(
            title_ru="Pending", status=Competition.Status.PENDING_APPROVAL, **event
        )
        cls.hidden = Competition.objects.create(
            title_ru="Hidden", status=Competition.Status.APPROVED, is_hidden=True, **event
        )
        cls.invite_only = Competition.objects.create(
            title_ru="Invite only", status=Competition.Status.APPROVED, invite_only=True, **event
        )
        Protocol.objects.create(competition=cls.invite_only, protocol_type=Protocol.ProtocolType.ABSOLUTE)
        # a ride together its author gathered on the trainer page, made into the invite-only event
        cls.invite_only_ride = GroupRide.objects.create(
            route="granfondo",
            route_name="Granfondo 2026",
            kind=GroupRide.Kind.RIDE,
            host=author,
            start_at=timezone.now() + datetime.timedelta(hours=1),
        )
        Competition.objects.filter(pk=cls.invite_only.pk).update(virtual_ride=cls.invite_only_ride.pk)
        CompetitionReport.objects.create(competition=cls.public, reported_by=author, reason="Wrong date")

        cls.news = NewsArticle.objects.create(title_ru="News", body_ru="<p>Text</p>")
        cls.hidden_news = NewsArticle.objects.create(title_ru="Hidden news", body_ru="<p>Text</p>", is_hidden=True)
        page = NewsPage(title="Probe news", slug="probe-news")
        NewsIndexPage.objects.live().get(locale__language_code="en").add_child(instance=page)
        page.save_revision().publish()
        cls.news_page = NewsPage.objects.get(pk=page.pk)

        cls.knowledge = KnowledgeIndexPage.objects.live().get(locale__language_code="en")
        cls.article = KnowledgeArticle.objects.create(title="Probe", slug="probe", locale="en", body="<p>Text</p>")
        cls.draft = DraftSubmission.objects.create(
            submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
            title="The author's draft",
            body="<p>Text</p>",
            locale="en",
            author=author,
        )
        cls.places_map = LocationsMapPage.objects.live().get(locale__language_code="en")

    def _check(self, probes: dict, table: dict) -> None:
        """Ask every probe as every kind of visitor -- pages by session, the API by token -- and compare."""
        answers: dict[str, list[str]] = {name: [] for name in probes}
        for kind in KINDS:
            person = self.people.get(kind)
            visitor = Visitor(person or AnonymousUser(), Client(), Client(), {})
            if person is not None:
                visitor.browser.force_login(person)
                visitor.headers = {"HTTP_AUTHORIZATION": f"Bearer {person.api_token}"}
            with translation.override("en"):
                for name, probe in probes.items():
                    answers[name].append(probe(self, visitor))
        got = {name: " ".join(row) for name, row in answers.items()}
        expected = {name: " ".join(row.split()) for name, row in table.items()}
        self.assertEqual(got, expected)

    def test_events(self):
        self._check(
            {
                "submit page": submit_page,
                "submit page offers": submit_page_offers,
                "moderation page": moderation_page,
                "another's pending event": pending_event,
                "public event offers": public_event_offers,
                "list: moderation link": list_moderation_link,
                "edit another's event": edit_others_event,
                "another's protocol sections": others_protocol_sections,
                "edit own event: organizer's": edit_own_event,
                "own event: timing config": own_timing_config,
                "event visibility": event_visibility,
                "moderation banner": moderation_banner,
                "repeat another's event": repeat_others_event,
                "own event: tracking settings": own_tracking_settings,
                "another's tracking settings": others_tracking_settings,
                "delete own event that is over": delete_own_event_over,
            },
            EVENTS,
        )

    def test_events_api(self):
        self._check(
            {
                "create": api_create,
                "own event: top": api_own_event("is_top"),
                "own event: hidden": api_own_event("is_hidden"),
                "another's pending event": api_pending_event,
                "another's protocol sections": api_others_protocol_sections,
                "invite-only protocols": api_invite_only_protocols,
                "invite-only event's ride": api_invite_only_ride,
                "own event: timing config": api_own_timing_config,
                "race for own event": api_race_for("own"),
                "race for another's event": api_race_for("another's"),
                "repeat another's event": api_repeat_others_event,
                "another's tracking settings": api_others_tracking_settings,
                "another's riders, editors'": api_others_riders,
                "delete own event that is over": api_delete_own_event_over,
                "watch a free rider": api_watch("free"),
                "watch own event's rider": api_watch("own event's"),
            },
            EVENTS_API,
        )

    def test_news_and_knowledge(self):
        self._check(
            {
                "news list: add": news_list_add,
                "news create page": news_create_page,
                "hidden news item": hidden_news,
                "news item: comment": news_comment,
                "news page offers": news_page_offers,
                "API hidden news": api_hidden_news,
                "API news cover: remove": api_remove_news_cover,
                "knowledge index offers": knowledge_index_offers,
                "knowledge article: comment": knowledge_comment,
                "API new draft": api_new_draft,
                "API drafts": api_drafts,
            },
            NEWS_AND_KNOWLEDGE,
        )

    def test_places_home_accounts(self):
        self._check(
            {
                "places map offers": places_map_offers,
                "add a place page": add_place_page,
                "API new venue": api_new_venue,
                "API places": api_places,
                "new album page": new_album_page,
                "home edit page": home_edit_page,
                "home page: edit link": home_edit_link,
                "API new home card": api_new_home_card,
                "partners page": partners_page,
                "API new partner": api_new_partner,
                "profile": profile,
                "needs email confirmation": needs_confirmation,
                "virtual rides page": virtual_rides_page,
                "user admin: privileges": user_admin_privileges,
                "teams in the admin": teams_in_the_admin,
                "admin: the site's members": admin_sites_members,
                "admin: Wagtail's users": admin_wagtails_users,
                "API assistant on news": api_assistant_on_news,
                "API cabinet: fold a section": api_fold_a_section,
            },
            PLACES_HOME_ACCOUNTS,
        )

    def test_people_without_accounts(self):
        self._check(
            {
                "limit": people_limit,
                "profile: their card": people_card,
                "API: the word": api_people_word,
                "API: add a person": api_add_person,
            },
            PEOPLE_WITHOUT_ACCOUNTS,
        )

    def test_statistics(self):
        self._check(
            {
                "statistics page": statistics_page,
                "menu: statistics": statistics_menu,
                "API statistics": api_statistics,
                "counted with the team": counted_with_the_team,
            },
            STATISTICS,
        )

    def test_service_accounts(self):
        self._check(
            {
                "profile: their card": service_accounts_card,
                "banner: none marked yet": service_account_banner,
                "mark them": mark_service_accounts,
                "API: the list": api_service_accounts,
            },
            SERVICE_ACCOUNTS,
        )

    def test_participants_rating(self):
        self._check(
            {
                "rating page": participants_rating_page,
                "API: the list": api_participants_rating,
                "API: its data": api_rating_data,
                "admin: its data": admin_rating_data,
            },
            PARTICIPANTS_RATING,
        )

    def test_training(self):
        self._check(
            {
                "Training page": training_page,
                "another member's Training": another_member_s_training_page,
                "API: my workouts": api_my_workouts,
                "API: another member's": api_another_member_s_workouts,
                "API: the ready workouts": api_ready_workouts,
                "API: add a ready workout": api_add_ready_workout,
                "API: show a hidden one again": api_show_a_hidden_ready_workout,
            },
            TRAINING,
        )
