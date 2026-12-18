"""Lightweight ICS parser for Chinese holiday calendars.

Only the fields we need are parsed: VEVENT blocks with SUMMARY, DTSTART and
DTEND. It handles RFC 5545 line folding, escaped text and all-day events where
DTEND is exclusive (the event ends at the start of that day).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import logging
import re

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class CalendarEvent:
    """A parsed calendar event."""

    summary: str
    start: date
    end: date  # exclusive: the event covers [start, end)

    def covers(self, day: date) -> bool:
        """Return True if this event covers the given day."""
        return self.start <= day < self.end


def _unfold_lines(text: str) -> list[str]:
    """Join folded ICS lines (a line starting with space/tab continues the previous)."""
    raw = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lines: list[str] = []
    for line in raw:
        if line[:1] in (" ", "\t") and lines:
            lines[-1] += line[1:]
        else:
            lines.append(line)
    return lines


def _unescape(value: str) -> str:
    """Unescape ICS TEXT values."""
    return (
        value.replace("\\n", "\n")
        .replace("\\N", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
    )


_DATE_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_DATETIME_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z?$")


def _parse_date_value(value: str) -> date | None:
    """Parse an ICS date or datetime value into a date.

    For timed events, DTEND may carry a time; we still normalize to date so the
    whole-day coverage logic stays consistent with all-day holiday events.
    """
    value = value.strip()
    m = _DATE_RE.match(value)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = _DATETIME_RE.match(value)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return None


def parse_ics(text: str) -> list[CalendarEvent]:
    """Parse ICS text into a list of CalendarEvent objects."""
    events: list[CalendarEvent] = []
    if not text:
        return events

    lines = _unfold_lines(text)
    in_event = False
    summary: str | None = None
    start: date | None = None
    end: date | None = None

    def flush() -> None:
        nonlocal summary, start, end
        if summary is not None and start is not None:
            # All-day events have exclusive DTEND; timed events with no DTEND
            # default to a single day.
            evt_end = end if end is not None else start + timedelta(days=1)
            if evt_end <= start:
                evt_end = start + timedelta(days=1)
            events.append(CalendarEvent(summary=summary.strip(), start=start, end=evt_end))
        summary, start, end = None, None, None

    for line in lines:
        upper = line.upper()
        if upper.startswith("BEGIN:VEVENT"):
            in_event = True
            summary, start, end = None, None, None
            continue
        if upper.startswith("END:VEVENT"):
            if in_event:
                flush()
            in_event = False
            continue
        if not in_event:
            continue
        if ":" not in line:
            continue
        prop, _, value = line.partition(":")
        prop_upper = prop.upper()
        # Strip parameters, e.g. DTSTART;VALUE=DATE -> DTSTART
        prop_name = prop_upper.split(";", 1)[0]
        if prop_name == "SUMMARY":
            summary = _unescape(value)
        elif prop_name == "DTSTART":
            start = _parse_date_value(value)
        elif prop_name == "DTEND":
            end = _parse_date_value(value)

    _LOGGER.debug("Parsed %d events from ICS", len(events))
    return events


def events_to_dict(events: list[CalendarEvent]) -> list[dict[str, str]]:
    """Serialize parsed events into JSON-safe dicts for persistent caching."""
    return [
        {"summary": e.summary, "start": e.start.isoformat(), "end": e.end.isoformat()}
        for e in events
    ]


def events_from_dict(items: list[dict[str, str]] | None) -> list[CalendarEvent]:
    """Rebuild parsed events from cached JSON data; skip malformed entries."""
    result: list[CalendarEvent] = []
    for item in items or []:
        try:
            result.append(
                CalendarEvent(
                    summary=str(item["summary"]),
                    start=date.fromisoformat(item["start"]),
                    end=date.fromisoformat(item["end"]),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return result
