"""A FinishProtocolGenerator config for an event with registration on the site (the maintainer, 2026-12-03).

The race-info file FinishProtocolGeneratorPython loads ("Load Race Info from file...", its key=value format under
"# FPG Race Info"). It carries only what is plain without asking the referee:

- Race Info: the event's name, day and place, and the protocol's words in the page's language (the API's `lang`);
- HTTP: the site's address and the event's token, the protocols published here as the race goes;
- Options as the maintainer set them for every race: DNF, DNS and DSQ counted and printed, a minimal time for lap of
  3 seconds (2026-12-24) and no time limit, the protocol refreshed every 30 seconds, the laps' difference not checked;
- Columns: their headers in the same language.

What it leaves out -- the race type and the modes, the files, which columns show -- keeps what FinishProtocolGenerator
has on screen: the referee sets it. The data files are read from the referee's own disk; a virtual race's from the
site, where the race writes them (trainer.race). The column headers and the laps' check need the latest
FinishProtocolGenerator, an older one passes them by. The file holds the token: it goes to an organizer or above who
sees the token.
"""

from django.utils import translation
from django.utils.translation import gettext, pgettext

from accounts import roles
from calendar_app.models import Competition
from calendar_app.visibility import can_manage_or_own
from locations.models import Level
from trainer.models import GroupRide

HEADER = "# FPG Race Info"
END = "End"
# the values FinishProtocolGenerator knows (its app/config.py)
FROM_SITE = "Get data from site"
LOCAL = "Use local data"
UPLOAD = "Upload"
MASS_START = "Mass/Splitted"
HTML_AND_DATA = "HTML + Data"
FILE_NAME = "fpg_info.txt"
REFRESH_S = 30
#: two marks of a rider nearer than this, in seconds, are one crossing: longer than a chronometer and a track differ by,
#: shorter than any lap (the maintainer, 2026-12-24)
MINIMAL_LAP_S = 3
SOURCES = ("StartListSource", "GroupTimesSource", "FinishTimesSource", "RemotePointsSource")


def races(competition: Competition):
    """The event's virtual races: those tied to it and not cancelled, the first to start first."""
    return competition.virtual_races.filter(kind=GroupRide.Kind.RACE, cancelled=False).order_by("start_at", "pk")


def may_download(user, competition: Competition) -> bool:
    """Whether ``user`` gets the event's config: an organizer or above who holds its token (the maintainer,
    2026-12-03) -- a participant who wrote the event holds the token but not this."""
    return roles.at_least(user, roles.TIMING_CONFIG) and can_manage_or_own(user, competition)


def offered(competition: Competition) -> bool:
    """A config is offered for an event that holds a token and takes its riders' entries here or has a virtual race."""
    if not competition.upload_token:
        return False
    return competition.registration_enabled or competition.registration_mode_locked or races(competition).exists()


def _one_line(value) -> str:
    # one field a line is the whole format: a line break in a title would start a field of its own
    return " ".join(str(value).split())


def _place(competition: Competition) -> str:
    """Where the event is: its two nearest named places, a hidden stand-in ("Other city") passed by."""
    names = (competition.place_name(level) for level in (Level.VENUE, Level.CITY, Level.REGION, Level.COUNTRY))
    return ", ".join([name for name in names if name][:2])


def _words(competition: Competition) -> list[tuple[str, str]]:
    """The protocol's words on its Race Info and Columns tabs, in the active language."""
    return [
        ("WeatherLabel", pgettext("protocol", "Weather")),
        ("TrackLabel", pgettext("protocol", "Track conditions")),
        ("OrganizerLabel", gettext("Organizer")),
        ("RefereeLabel", pgettext("protocol", "Chief referee")),
        ("SecretaryLabel", pgettext("protocol", "Chief secretary")),
        ("PlaceLabel", pgettext("protocol", "Place")),
        ("IdLabel", gettext("Bib")),
        ("NameLabel", gettext("Full name")),
        ("AgeLabel", gettext("Year of birth")),
        ("TeamLabel", gettext("Team")),
        ("CityLabel", gettext("City")),
        ("GroupLabel", gettext("Category")),
        ("OverallResultsLabel", gettext("Absolute results")),
        ("AdditionalInfoLabel", competition.additional_info_field_label),
        ("TimeShiftLabel", pgettext("protocol", "Start time")),
        ("FinishTimeLabel", gettext("Time")),
        ("TimeDifferenceLabel", pgettext("protocol", "(gap)")),
        ("NotRiddenLabel", pgettext("protocol", "not ridden")),
        ("QualificationPlaceLabel", pgettext("protocol", "Qualification place")),
        ("LapName", pgettext("protocol", "Lap")),
        ("LapAdditionalInfo", pgettext("protocol", "Lap finish time")),
        ("NFinishedLapsLabel", pgettext("protocol", "(laps)")),
        ("ButtonsLabel", pgettext("protocol", "Show/Hide<BR>CP Splits<BR>By Lap")),
        ("AllButtonsLabel", pgettext("protocol", "Show/Hide<BR>Additional Statistics<BR>By Lap")),
    ]


def config(competition: Competition, site_url: str, language: str) -> str:
    """The file's text, its words in `language`: the event's name, day and place (a virtual race's route), the options
    and the column headers, the site's address and the event's token; a virtual race also its type and as many remote
    points as it has control points."""
    rides = list(races(competition))
    with translation.override(language):
        name = competition.title
        place = rides[-1].route_name if rides else _place(competition)
        words = _words(competition)
    fields: list[tuple[str, object]] = [
        ("RaceName", name),
        ("RaceDate", competition.date_start.strftime("%d.%m.%Y")),
        ("RacePlace", place),
        *words,
        ("MinimalTimeForLap", MINIMAL_LAP_S),
        ("TimeLimit", 0),
        ("PrintDNF", 1),
        ("PrintDNS", 1),
        ("PrintDSQ", 1),
        ("DisableDNF", 0),
        ("DisableDNS", 0),
        ("DisableDSQ", 0),
        ("AutoRefreshEnabled", 1),
        ("AutoRefreshInterval", REFRESH_S),
        ("CheckLapsDifference", 0),
        *((source, FROM_SITE if rides else LOCAL) for source in SOURCES),
    ]
    if rides:
        fields += [
            ("RaceType", MASS_START),
            ("NRemotePoints", max(len(ride.controls or []) for ride in rides)),
        ]
    fields += [
        ("HttpSiteUrl", site_url),
        ("HttpUploadToken", competition.upload_token or ""),
        ("HttpIsLive", 1),
        ("HttpGroupsAction", UPLOAD),
        ("HttpAbsoluteAction", UPLOAD),
        ("HttpProtocolFormat", HTML_AND_DATA),
        ("ProtocolLanguage", language),
    ]
    return "\n".join([HEADER, *(f"{key}={_one_line(value)}" for key, value in fields), END]) + "\n"
