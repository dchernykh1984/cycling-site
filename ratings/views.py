"""The pages of the ratings (issue #436): the organizers' ratings, a participant's review of an event, and the
participants' rating -- its lists and a person's card."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.cache import patch_cache_control
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.utils.translation import gettext
from django.views import View
from django.views.generic import TemplateView

from accounts import roles
from accounts.models import User
from assistant import llm
from calendar_app.guest_region import is_bot, nearest_region, visitor_point
from calendar_app.models import Competition
from calendar_app.visibility import can_manage_or_own
from ratings import digest, form, participants, rules, scores
from ratings.models import AgeGroup


def _back(request, competition) -> str:
    """Where to go after answering: the page the request came from, else the event's page."""
    target = request.POST.get("next") or request.GET.get("next") or ""
    safe = url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    )
    return target if safe else competition.get_absolute_url()


class ReviewView(LoginRequiredMixin, View):
    """A participant's review of an event they took part in, or their refusal to give one: either is
    the answer, once. A member who may not review it, or answered already, finds no page."""

    template_name = "ratings/review.html"

    def _page(self, request, competition, raw=None, errors=None):
        raw = raw or {}
        rows = [
            {"question": question, "value": raw.get(question.key, ""), "error": (errors or {}).get(question.key)}
            for question in form.QUESTIONS
        ]
        return render(
            request,
            self.template_name,
            {
                "competition": competition,
                "rows": rows,
                "score": form.SCORE,
                "scores": range(form.LOWEST, form.HIGHEST + 1),
                "text_length": form.TEXT_LENGTH,
                "next": _back(request, competition),
                # The page is the request itself: the banner's answers would come back to a page gone
                "review_requests": [],
            },
        )

    def get(self, request, pk):
        competition = get_object_or_404(Competition, pk=pk)
        if not rules.reviewable(request.user, competition):
            raise Http404
        return self._page(request, competition)

    def post(self, request, pk):
        competition = get_object_or_404(Competition, pk=pk)
        target = _back(request, competition)
        if "decline" in request.POST:
            if rules.answer(request.user, competition):
                messages.info(request, gettext("We will not ask about this event again."))
            return redirect(target)
        answers, errors = form.clean(request.POST)
        if errors:
            if not rules.reviewable(request.user, competition):
                raise Http404
            return self._page(request, competition, request.POST, errors)
        if rules.answer(request.user, competition, answers):
            messages.success(request, gettext("Thank you! Nobody will know the review is yours."))
        else:
            messages.error(request, gettext("This event cannot be rated, or you have answered already."))
        return redirect(target)


class RatingsView(TemplateView):
    """The Ratings tab: the organizers rated by the participants of their events, the best first."""

    template_name = "ratings/index.html"

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            organizers=scores.organizers(),
            public_from=scores.PUBLIC_FROM,
            own_digests=digest.of_author(self.request.user),
            digest_from=digest.DIGEST_FROM,
            meta_title=gettext("Ratings"),
            **kwargs,
        )


class SummaryView(LoginRequiredMixin, View):
    """What the participants think of an event, for the people who edit it -- its author, the admins and
    the owners: the figures, and the digest the language model writes by a button. Anybody else finds no
    page."""

    template_name = "ratings/summary.html"

    def _event(self, request, pk):
        competition = get_object_or_404(Competition, pk=pk)
        if not can_manage_or_own(request.user, competition):
            raise Http404
        return competition

    def get(self, request, pk):
        competition = self._event(request, pk)
        figures = digest.figures(competition)
        summary = digest.kept(competition) if figures["shown"] else None
        return render(
            request,
            self.template_name,
            {
                "competition": competition,
                "figures": figures,
                "summary": summary,
                "outdated": figures["shown"] and (summary is None or summary.reviews < figures["reviews"]),
                "digest_from": digest.DIGEST_FROM,
            },
        )

    def post(self, request, pk):
        competition = self._event(request, pk)
        try:
            digest.write(competition)
        except ValueError:
            pass  # too few reviews: the page says so
        except llm.UnavailableError:
            messages.error(
                request,
                gettext("The digest could not be written now: the language model did not answer. Try again later."),
            )
        return redirect("ratings:summary", pk=competition.pk)


def _pick(items, value):
    """The item a query names by its id, or None."""
    value = str(value or "")
    return next((item for item in items if str(item.pk) == value), None) if value.isdecimal() else None


def _preferred_group(user, groups):
    """The first group of a discipline or a direction the member keeps in their calendar's preferences."""
    if not user.is_authenticated:
        return None
    disciplines = set(user.preferred_disciplines.values_list("pk", flat=True))
    directions = set(user.preferred_directions.values_list("pk", flat=True))
    for group in groups:
        if any(d.pk in disciplines or d.category_id in directions for d in group.disciplines.all()):
            return group
    return None


def _preferred_place(request, places):
    """The deepest place of the list holding the member's preferred places, or a guest's region."""
    user = request.user
    if user.is_authenticated:
        wanted = [location.path for location in user.preferred_locations.all()]
    else:
        # a crawler or a link preview reads the list as it is, as the calendar does
        point = None if is_bot(request) else visitor_point(request)
        region = nearest_region(point) if point else None
        wanted = [region.path] if region is not None else []
    held = [place for place in places if any(path.startswith(place.path) for path in wanted)]
    return max(held, key=lambda place: len(place.path)) if held else None


def _sex(request, snap, group, asked):
    if asked in participants.SEXES:
        return asked
    user = request.user
    if user.is_authenticated and user.gender in participants.SEXES:
        return user.gender
    board = snap.boards.get(group.pk, {}) if group is not None else {}
    counts = {sex: sum(1 for key in board if snap.people[key].sex == sex) for sex in participants.SEXES}
    return max(participants.SEXES, key=lambda sex: counts[sex])


def choose(request, snap, query) -> dict:
    """What a list shows: what the query names; on a bare visit, the reader's preferences -- the groups of their
    calendar's disciplines and directions, their places, a guest's region -- else the biggest group, anywhere."""
    groups = participants.groups_with_people(snap)
    fresh = not query
    group = _pick(groups, query.get("group")) or (_preferred_group(request.user, groups) if fresh else None)
    if group is None and groups:
        group = max(groups, key=lambda g: (len(snap.boards[g.pk]), -g.order, -g.pk))
    places = participants.places_of(snap, group)
    place = _pick(places, query.get("place")) or (_preferred_place(request, places) if fresh else None)
    age_groups = list(AgeGroup.objects.all())
    # The places' tree shown in a plain list: a region under its country, a city under its region
    place_options = [(option, "\u00a0\u00a0" * (option.depth - 1) + option.name) for option in places]
    return {
        "groups": groups,
        "group": group,
        "place_options": place_options,
        "sex": _sex(request, snap, group, query.get("sex")),
        "age_groups": age_groups,
        "age_group": _pick(age_groups, query.get("age")),
        "places": places,
        "place": place,
        "pool": query.get("pool") or None,
    }


class ParticipantsView(TemplateView):
    """The participants' rating: one group's list, by sex, age group and place, the strongest first."""

    template_name = "ratings/participants.html"

    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        if not request.user.is_authenticated and not request.GET:
            # A bare page opens on a guest's region, which no address or cache key carries: no shared cache may hand
            # one guest's region to the next
            patch_cache_control(response, private=True, no_store=True)
        return response

    def get_context_data(self, **kwargs):
        snap = participants.snapshot()
        chosen = choose(self.request, snap, self.request.GET)
        found = participants.listing(
            snap, chosen["group"], chosen["sex"], chosen["age_group"], chosen["place"], chosen["pool"]
        )
        user = self.request.user
        you = next((row for row in found.rows if user.is_authenticated and row.person.key == f"u{user.pk}"), None)
        # A link to another pool keeps the rest of the choice, whatever of it came from the reader's preferences
        state = {
            "group": chosen["group"].pk if chosen["group"] else "",
            "sex": chosen["sex"],
            "age": chosen["age_group"].pk if chosen["age_group"] else "",
            "place": chosen["place"].pk if chosen["place"] else "",
        }
        return super().get_context_data(
            **chosen,
            listing=found,
            you=you,
            pool_links=[("?" + urlencode({**state, "pool": pool}), count) for pool, count in found.other_pools],
            sexes=[(value, label) for value, label in User.Gender.choices if value in participants.SEXES],
            meta_title=gettext("Participants' rating"),
            **kwargs,
        )


class PersonView(TemplateView):
    """A person's card: every rating group they are in, their places, and the races the rating was made of."""

    template_name = "ratings/person.html"

    def get_context_data(self, **kwargs):
        snap = participants.snapshot()
        key = self.kwargs["key"]
        person = snap.people.get(key)
        found = participants.standings(snap, key)
        if person is None or not found:
            raise Http404
        competitions = Competition.objects.in_bulk(
            {meta.competition_id for standing in found for _score, meta in standing.entry.races}
        )
        cards = [
            {
                "standing": standing,
                # the latest race first
                "races": [
                    (score, meta, competitions.get(meta.competition_id))
                    for score, meta in reversed(standing.entry.races)
                ],
            }
            for standing in found
        ]
        # An entry made under somebody's account in another name: the admins see whose account it was
        entered_by = None
        if person.flagged and roles.at_least(self.request.user, roles.MANAGE_RATINGS):
            entered_by = User.objects.filter(pk=person.owner_id).first()
        return super().get_context_data(
            person=person, cards=cards, entered_by=entered_by, meta_title=person.name, **kwargs
        )
