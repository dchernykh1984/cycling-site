"""A FinishProtocolGenerator config for an event's virtual race (the maintainer, 2026-12-03).

The race-info file FinishProtocolGeneratorPython loads ("Load Race Info from file...", its key=value format under
"# FPG Race Info"), set to read the start list, the groups' start times, the finishes and the control points from the
site with the event's token -- the race writes them there (trainer.race) -- and to publish its protocols back. It holds
the token, so only those who see the token get it.
"""

from django.utils import translation

from calendar_app.models import Competition
from trainer.models import GroupRide

HEADER = "# FPG Race Info"
END = "End"
# the values FinishProtocolGenerator knows (its app/config.py)
FROM_SITE = "Get data from site"
UPLOAD = "Upload"
MASS_START = "Mass/Splitted"
HTML_AND_DATA = "HTML + Data"
FILE_NAME = "fpg_info.txt"


def races(competition: Competition):
    """The event's virtual races: those tied to it and not cancelled, the first to start first."""
    return competition.virtual_races.filter(kind=GroupRide.Kind.RACE, cancelled=False).order_by("start_at", "pk")


def offered(competition: Competition) -> bool:
    """A config is offered for an event that holds a token and a virtual race to read the timing of."""
    return bool(competition.upload_token) and races(competition).exists()


def _one_line(value) -> str:
    # one field a line is the whole format: a line break in a title would start a field of its own
    return " ".join(str(value).split())


def config(competition: Competition, site_url: str, language: str) -> str:
    """The file's text: the event's name and day in `language`, the race's route as its place, as many remote points
    as the race has control points, and the site's address and the event's token."""
    rides = list(races(competition))
    with translation.override(language):
        name = competition.title
    fields = [
        ("RaceName", name),
        ("RaceDate", competition.date_start.strftime("%d.%m.%Y")),
        ("RacePlace", rides[-1].route_name if rides else ""),
        ("RaceType", MASS_START),
        ("StartListSource", FROM_SITE),
        ("GroupTimesSource", FROM_SITE),
        ("FinishTimesSource", FROM_SITE),
        ("RemotePointsSource", FROM_SITE),
        ("NRemotePoints", max((len(ride.controls or []) for ride in rides), default=0)),
        ("HttpSiteUrl", site_url),
        ("HttpUploadToken", competition.upload_token or ""),
        ("HttpIsLive", 1),
        ("HttpGroupsAction", UPLOAD),
        ("HttpAbsoluteAction", UPLOAD),
        ("HttpProtocolFormat", HTML_AND_DATA),
        ("ProtocolLanguage", language),
    ]
    return "\n".join([HEADER, *(f"{key}={_one_line(value)}" for key, value in fields), END]) + "\n"
