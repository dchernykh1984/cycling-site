"""The text an event's "Share" hands a chat (issue #613), and the words it is made of.

Made here, on the server, in the page's language, and handed to the share button whole: never
rebuilt in the browser. The calendar's list of days heads its days with ``day_heading`` and names
the day a race ends with ``day_label`` (``views.day_groups``), so the text names a day as the list
does and the two cannot drift apart.
"""

import datetime

from locations.models import Level


def day_label(day: datetime.date, words: dict) -> str:
    """A day as a date names it: "22 October", the month in its Russian case.

    ``words`` is ``calendar_date_words()``, asked once for all the days a page names.
    """
    return f"{day.day} {words['months'][day.month - 1]}"


def day_heading(day: datetime.date, words: dict) -> str:
    """A day as the calendar's list of days heads it: "22 October, Thursday"."""
    return f"{day_label(day, words)}, {words['weekdays'][day.weekday()]}"


def day_words(event) -> str:
    """The event's first day as the list of days heads it -- "13 December, Sunday" --, and for an
    event over several days an en dash and the day it ends, as the list writes it beside the title.
    """
    from calendar_app.views import calendar_date_words  # the views use this module: import late

    words = calendar_date_words()
    text = day_heading(event.date_start, words)
    if event.date_end and event.date_end > event.date_start:
        text = f"{text} \u2013 {day_label(event.date_end, words)}"
    return text


def place_words(event) -> str:
    """Where the event is, as its text for a chat names it: "Medeu, Almaty".

    The venue's and the city's own names, each where it has one -- a hidden stand-in nobody named
    has none (``place_name``) --; when neither has, the nearest place above that has: the region,
    else the country. "" when no place has a name of its own.
    """
    own = [name for name in (event.place_name(Level.VENUE), event.place_name(Level.CITY)) if name]
    if own:
        return ", ".join(dict.fromkeys(own))  # a venue named as its city is named once
    return event.place_name(Level.REGION) or event.place_name(Level.COUNTRY)


def chat_text(event, link: str) -> str:
    """What "Share" hands a chat for ``event``, in the active language: a line each for its day,
    its place, its title and ``link`` -- the address the button hands over, an invite-only event's
    invitation --, in this order; a line with nothing to say is left out.
    """
    lines = (
        day_words(event),  # with the start time after the day, once #614 gives an event one: ", 08:00"
        place_words(event),
        event.title,
        link,
    )
    return "\n".join(line for line in lines if line)
