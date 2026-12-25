"""The whole site at once, for the tests that go round every page of it: a world with a row in each of its lists, as
many more as asked, and the address of every page over that world. A new page comes under those tests by itself. The
world's names are no words of any language, so that a word found on a page is the site's own."""

import datetime
import itertools
import uuid
from functools import cached_property

from allauth.account.models import EmailAddress
from django.core.files.base import ContentFile
from django.db.models import Model
from django.urls import LocalePrefixPattern, URLPattern, get_resolver, reverse
from django.urls.resolvers import RoutePattern
from django.utils import timezone, translation
from wagtail.models import Page

from accounts.models import ManagedMember, ManagerInvite, User, VirtualMember, VirtualMemberTransfer
from assistant.models import Conversation
from calendar_app.models import Competition, CompetitionChange, Discipline, DisciplineCategory, EventType
from event_photos.models import BibObservation, DeclaredBib, ExternalAlbum, IndexedPhoto, IssuedBib
from gallery.models import Album, Photo
from home.models import HomeCard, HomePage, Partner
from knowledge.models import DraftSubmission, KnowledgeArticle
from locations.models import Location
from news.models import NewsArticle
from protocols.models import Protocol, ProtocolSection
from ratings.models import AgeGroup, RatingGroup
from registrations.tests import make_category, make_open_competition, make_registration
from tracking.models import EventTracking, Gate, HelpCall, Track, TrackSource
from trainer.models import GroupRide, VirtualRide
from training.models import FtpValue, ReadyWorkout, WeightEntry, Workout

PICTURE = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00"
    b"\x01\x00\x00\x02\x02D\x01\x00;"
)
STEPS = [{"kind": "power", "min": 10, "w": 130, "w_hi": 170}]


def in_languages(name: str, words: str) -> dict:
    return {f"{name}_{code}": words for code in ("ru", "kk", "en")}


class World:
    """An owner, who sees every page, an organizer and a rider; one event with all an event can have; ``grow`` adds rows
    to every list of the site."""

    def __init__(self, language: str = "ru") -> None:
        self.language = language  # of what belongs to one language, an article
        self._number = itertools.count(1)
        HomePage.objects.update(title="Zq home", draft_title="Zq home")
        self.owner = self.person(User.Role.OWNER)
        self.organizer = self.person(User.Role.ORGANIZER)
        self.rider = self.person(User.Role.PARTICIPANT)
        self.region = Location.add_root(**in_languages("name", "Zq land")).add_child(**in_languages("name", "Zq side"))
        self.kind = DisciplineCategory.objects.create(**in_languages("name", "Zq sport"))
        self.rated = Discipline.objects.create(category=self.kind, **in_languages("name", "Zq race"))
        RatingGroup.objects.create(**in_languages("name", "Zq rating")).disciplines.add(self.rated)
        AgeGroup.objects.create(**in_languages("name", "Zq ages"))
        self.event = self.make_event()
        self.group = make_category(self.event, name="Zq group")
        self.tracking = EventTracking.objects.create(competition=self.event, enabled=True)
        self.album = Album.objects.create(**in_languages("title", "Zq album"), date=self.today, competition=self.event)
        self.outside = ExternalAlbum.objects.create(
            competition=self.event, folder_url="https://www.dropbox.com/scl/fo/a/b?rlkey=c", imported_at=timezone.now()
        )
        self.news = self._news()
        self.article = KnowledgeArticle.objects.create(**self._article(), locale=language)
        self.mine = make_registration(self.event, user=self.rider, category=self.group, last_name="Zq", first_name="Me")
        self.bib = DeclaredBib.objects.create(competition=self.event, bib="9001", user=self.rider)
        self.closed = self.make_event(invite_only=True)

    @property
    def today(self) -> datetime.date:
        return timezone.localdate()

    def word(self) -> str:
        return f"Zq{next(self._number)}"

    def person(self, role=User.Role.PARTICIPANT) -> User:
        name = self.word().lower()
        user = User.objects.create_user(
            name, f"{name}@example.com", role=role, first_name="Zq", last_name=name, gender="M"
        )
        User.objects.filter(pk=user.pk).update(
            birth_date=datetime.date(1990, 1, 1), virtual_members_consent_at=timezone.now(), api_token=uuid.uuid4()
        )
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        user.refresh_from_db()
        return user

    def _article(self) -> dict:
        word = self.word()
        return {"title": word, "slug": word.lower(), "body": f"<p>{word}</p>", "published_at": timezone.now()}

    def _news(self) -> NewsArticle:
        return NewsArticle.objects.create(**self._article(), intro=self.word())

    def make_event(self, in_days: int = 5, **fields) -> Competition:
        word = self.word()
        city = self.region.add_child(**in_languages("name", f"{word} town"))
        event = make_open_competition(
            **{
                "submitted_by": self.owner,
                "location": city.add_child(**in_languages("name", f"{word} place"), lat=43.2, lng=76.9),
                "date_start": self.today + datetime.timedelta(days=in_days),
                **in_languages("title", word),
                **in_languages("description", f"<p>{word}</p>"),
                **fields,
            }
        )
        event.disciplines.add(Discipline.objects.create(category=self.kind, **in_languages("name", word)))
        event.event_types.add(EventType.objects.create(**in_languages("name", word)))
        event.schedule.create(day=1, time=datetime.time(9), is_start=True, **in_languages("text", word))
        return event

    def grow(self, count: int) -> None:
        for _ in range(count):
            self._grow_calendar()
            self._grow_event()
            self._grow_rest()

    def _grow_calendar(self) -> None:
        """An event for each list of events: to come and entered, of each kind that waits; a race over."""
        coming = self.make_event()
        make_registration(coming, user=self.rider, category=make_category(coming, name=self.word()))
        coming.favorited_by.create(user=self.rider)
        coming.reports.create(reason=self.word(), reported_by=self.person())
        self._grow_race()
        author = self.person()
        self.make_event(status=Competition.Status.PENDING_APPROVAL, submitted_by=author)
        self.make_event(status=Competition.Status.PENDING_APPROVAL, submitted_by=self.rider)
        self.make_event(invite_only=True)
        changed = self.make_event(submitted_by=author)
        later = {"date_start": self.today + datetime.timedelta(days=30), "location_id": self.event.location_id}
        rows = [
            {"day": 1, "time": "10:00", "is_start": True, "location": self.event.location_id, "lat": None, "lng": None}
        ]
        rows[0] |= in_languages("text", self.word())
        CompetitionChange.objects.create(
            competition=changed, values={"title_ru": self.word(), **later, "schedule": rows}, submitted_by=author
        )
        start = timezone.now() + datetime.timedelta(days=5)
        self.make_event(virtual_ride=GroupRide.objects.create(host=author, route="medeu", start_at=start).pk)
        venue = Location.propose_venue(self.region.get_children().first(), self.word(), submitted_by=author)
        self.make_event(status=Competition.Status.PENDING_APPROVAL, submitted_by=author, location=venue)

    def _grow_race(self) -> None:
        """A race the rider and one more rode: its results make their ratings, and it waits for their reviews."""
        race = self.make_event(in_days=-3)
        race.disciplines.set([self.rated])
        group = make_category(race, name=self.word())
        rows = []
        for bib, rider in (("1", self.rider), ("2", self.person())):
            named = {"last_name": rider.last_name, "first_name": rider.first_name}
            entry = make_registration(race, user=rider, category=group, **named)
            IssuedBib.objects.create(competition=race, registration=entry, bib=bib, state="active")
            rows.append({"cells": {"place": bib, "bib": bib, "name": rider.last_name}})
        columns = [{"id": role, "role": role} for role in ("place", "bib", "name")]
        table = {"type": "table", "columns": columns, "rows": rows}
        document = {"schema": 1, "sections": [table]}
        race.protocols.create(protocol_type="absolute", section=1, is_live=False, document=document)

    def _grow_event(self) -> None:
        """A row in each list of the one event's pages."""
        rider, bib, now = self.person(), str(next(self._number)), timezone.now()
        entry = make_registration(self.event, user=rider, category=self.group, last_name=self.word())
        IssuedBib.objects.create(competition=self.event, registration=entry, bib=bib, state="active")
        DeclaredBib.objects.create(competition=self.event, bib=bib, user=rider)
        self.event.comments.create(author=rider, body=self.word())
        self.event.materials.create(title=self.word(), url="https://example.com/")
        self.event.schedule.create(day=1, time=datetime.time(10), **in_languages("text", self.word()))
        section = ProtocolSection.objects.create(competition=self.event, number=int(bib) + 1, name=self.word())
        for kind in Protocol.ProtocolType.values:
            Protocol.objects.create(
                competition=self.event,
                protocol_type=kind,
                section=section.number,
                html_file=ContentFile(b"<p>Zq</p>", "a.html"),
            )
        photo = IndexedPhoto.objects.create(
            album=self.outside,
            photo_uuid=uuid.uuid4(),
            original_path=f"{bib}.jpg",
            original_sha256="0" * 64,
            original_bytes=1,
            processing_state="processed",
        )
        BibObservation.objects.create(photo=photo, value=bib, state="accepted", method="hand")
        Gate.objects.create(tracking=self.tracking, kind="line_either", name=self.word())
        track = Track.objects.create(tracking=self.tracking, registration=entry, user=rider, newest_at=now)
        source = TrackSource.objects.create(track=track, source="phone")
        HelpCall.objects.create(track=track, source=source, call_id=bib, at=now)

    def _grow_rest(self) -> None:
        word, author, now = self.word(), self.person(), timezone.now()
        for kind in ("knowledge_article", "news"):
            for by in (author, self.rider):
                DraftSubmission.objects.create(
                    author=by, submission_type=kind, locale=self.language, title=self.word(), body=f"<p>{word}</p>"
                )
        self._news()
        for locale in ("ru", "kk", "en"):
            KnowledgeArticle.objects.create(**self._article(), locale=locale, category=self.word())
        self.news.comments.create(author=author, body=word)
        self.article.comments.create(author=author, body=word)
        kid = VirtualMember.objects.create(
            owner=self.rider, last_name=word, first_name="Zq", gender="F", birth_date=datetime.date(2015, 1, 1)
        )
        make_registration(self.event, virtual_member=kid, category=self.group, last_name=word, first_name="Zq")
        ManagedMember.objects.create(manager=self.rider, member=author, accepted_at=now)
        ManagedMember.objects.create(manager=self.rider, member=self.person())
        Album.objects.create(**in_languages("title", word), date=self.today)
        Photo.objects.create(album=self.album, image=self._picture(), thumbnail=self._picture(), caption=word)
        HomeCard.objects.create(**in_languages("title", word), **in_languages("body", word))
        Partner.objects.create(**in_languages("name", word), url="https://example.com/", logo=self._picture())
        day = self.today - datetime.timedelta(days=next(self._number) % 300 + 1)
        VirtualRide.objects.create(user=self.rider, route="medeu", duration_s=600, distance_m=5000, finished_at=now)
        Workout.objects.create(owner=self.rider, name=word, steps=STEPS, date=self.today)
        ReadyWorkout.objects.create(group="base", name=word, steps=STEPS)
        FtpValue.objects.create(user=self.rider, day=day, watts=200, kind="test")
        WeightEntry.objects.create(user=self.rider, day=day, kg=70, where="training")

    def _picture(self) -> ContentFile:
        return ContentFile(PICTURE, f"{self.word()}.gif")

    @cached_property
    def _numbered(self) -> list[tuple[str, Model]]:
        """What the number in an address is of, by the beginning of the address's name: the first that fits."""
        drafts = DraftSubmission.objects
        return [
            ("competition_delete_comment", self.event.comments.earliest("pk")),
            ("news_article_delete_comment", self.news.comments.earliest("pk")),
            ("knowledge_article_delete_comment", self.article.comments.earliest("pk")),
            ("news_submission", drafts.filter(submission_type="news").earliest("pk")),
            ("knowledge_submission", drafts.filter(submission_type="knowledge_article").earliest("pk")),
            ("news_", self.news),
            ("knowledge_", self.article),
            ("gallery_album", self.album),
            ("gallery_photo", self.album.photos.earliest("pk")),
            ("home_card", HomeCard.objects.earliest("pk")),
            ("partner", Partner.objects.earliest("pk")),
            ("location", Location.objects.get(pk=self.event.location_id)),
            ("account_virtual", self.rider.virtual_members.earliest("pk")),
            ("ratings:review", Competition.objects.filter(disciplines=self.rated).earliest("pk")),
            ("protocol_sections", self.event),
            ("protocol", self.event.protocols.earliest("pk")),
            ("", self.event),
        ]

    @cached_property
    def _keys(self) -> dict:
        coach = self.person()
        child = VirtualMember.objects.create(
            owner=coach, last_name="Zq", first_name="Zq", gender="F", birth_date=datetime.date(2015, 1, 1)
        )
        return {
            "account_managing_join": ManagerInvite.objects.create(manager=coach).key,
            "account_virtual_claim": VirtualMemberTransfer.objects.create(person=child, to="mentor").key,
            "tracking_invite": self.tracking.key,
            "competition_invite": self.closed.invite_key,
            "ratings:person": f"u{self.rider.pk}",
        }

    @cached_property
    def of_api(self) -> dict:
        """The same for the API's addresses, by the names its description gives their parts."""
        return {
            "competition_id": self.event.pk,
            "registration": self.mine.pk,
            "registration_id": self.mine.pk,
            "declared_bib_id": self.bib.pk,
            "location_id": self.event.location_id,
            "category_id": self.kind.pk,
            "article_id": self.article.pk,
            "draft_id": DraftSubmission.objects.earliest("pk").pk,
            "album_id": self.album.pk,
            "photo_id": self.album.photos.earliest("pk").pk,
            "pk": {"news": self.news.pk},
            "event-photos": {"album_id": self.outside.pk, "photo_id": self.outside.photos.earliest("pk").pk},
            "protocol_id": self.event.protocols.earliest("pk").pk,
            "competition_token": self.event.upload_token,
            "bib": "9001",
            "key": f"u{self.rider.pk}",
            "ride_id": self.rider.virtual_rides.earliest("pk").pk,
            "group_id": GroupRide.objects.earliest("pk").pk,
            "workout_id": self.rider.workouts.earliest("pk").pk,
            "ready_id": ReadyWorkout.objects.earliest("pk").pk,
            "user_id": self.rider.pk,
            "member_id": self.rider.pk,
            "conversation_id": Conversation.objects.create(started_by=self.owner).pk,
        }

    def address(self, name: str, language: str = "ru") -> str:
        """The address of the page called ``name``, in the language."""
        parts = {
            "pk": next(one for start, one in self._numbered if name.startswith(start)).pk,
            "competition_pk": self.event.pk,
            "page_pk": 1,
            "reg_pk": self.mine.pk,
            "registration": self.mine.pk,
            "album_pk": self.outside.pk,
            "photo_pk": self.outside.photos.earliest("pk").pk,
            "bib_pk": self.bib.pk,
            "key": self._keys.get(name, "none"),
            "digest": "0" * 12,
            "service": "strava",
        }
        asked = named_addresses()[name].pattern.converters
        if name == "competition_invite":
            parts["pk"] = self.closed.pk
        with translation.override(language):
            return reverse(name, kwargs={part: parts.get(part, 0) for part in asked})

    def pages(self, language: str = "ru") -> dict[str, str]:
        """The address of every page in the language, by its name; those of the site's own tree of pages, which have
        none, by their kind, and the article's."""
        tree = Page.objects.live().filter(depth__gt=1, locale__language_code=language).specific()
        return {
            **{name: self.address(name, language) for name in named_addresses()},
            **{type(page).__name__: page.get_url() for page in tree},
            "article": self.article.get_absolute_url(),
        }


def named_addresses() -> dict[str, URLPattern]:
    """The site's own addresses under a language prefix, by their names."""

    def walk(resolver, space: str):
        for pattern in resolver.url_patterns:
            if isinstance(pattern, URLPattern):
                if pattern.name and isinstance(pattern.pattern, RoutePattern):
                    yield f"{space}{pattern.name}", pattern
            else:
                yield from walk(pattern, f"{space}{pattern.namespace}:" if pattern.namespace else space)

    prefixed = [one for one in get_resolver().url_patterns if isinstance(one.pattern, LocalePrefixPattern)]
    return dict(itertools.chain.from_iterable(walk(resolver, "") for resolver in prefixed))
