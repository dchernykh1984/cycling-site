"""The words an event's "Share" hands a chat (issue #613).

The calendar's list of days heads its days with ``day_heading`` and names the day a race ends with
``day_label`` (``views.day_groups``), so a day reads alike wherever the site names it this way.
"""

import datetime


def day_label(day: datetime.date, words: dict) -> str:
    """A day as a date names it: "22 October", the month in its Russian case.

    ``words`` is ``calendar_date_words()``, asked once for all the days a page names.
    """
    return f"{day.day} {words['months'][day.month - 1]}"


def day_heading(day: datetime.date, words: dict) -> str:
    """A day as the calendar's list of days heads it: "22 October, Thursday"."""
    return f"{day_label(day, words)}, {words['weekdays'][day.weekday()]}"
