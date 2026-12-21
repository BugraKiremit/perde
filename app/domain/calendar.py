"""Gösterim programını takvim uygulamalarının okuduğu iCalendar (RFC 5545) metnine çevirir."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone

TURKEY = timezone(timedelta(hours=3))
MAX_LINE_BYTES = 75


@dataclass(frozen=True)
class CalendarEvent:
    uid: str
    title: str
    description: str
    location: str
    starts_at: datetime
    ends_at: datetime


def _escape(value: str) -> str:
    value = value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return value.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")


def _fold(line: str) -> str:
    """75 baytı aşan satırı böler; çok baytlı Türkçe harfleri ortadan ayırmaz."""
    parts, current, size = [], "", 0
    for char in line:
        width = len(char.encode())
        if size + width > MAX_LINE_BYTES:
            parts.append(current)
            current, size = " ", 1
        current += char
        size += width
    return "\r\n".join([*parts, current])


def _utc(moment: datetime) -> str:
    """Program saatleri Türkiye saatidir; takvime UTC yazılır."""
    local = moment.replace(tzinfo=TURKEY) if moment.tzinfo is None else moment
    return local.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def build_calendar(name: str, events: Iterable[CalendarEvent], stamp: datetime) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Perde//Festival Programi//TR",
        f"X-WR-CALNAME:{_escape(name)}",
    ]
    for event in events:
        lines += [
            "BEGIN:VEVENT",
            f"UID:{event.uid}",
            f"DTSTAMP:{_utc(stamp)}",
            f"DTSTART:{_utc(event.starts_at)}",
            f"DTEND:{_utc(event.ends_at)}",
            f"SUMMARY:{_escape(event.title)}",
            f"DESCRIPTION:{_escape(event.description)}",
            f"LOCATION:{_escape(event.location)}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
