"""Gösterim programı: filmleri seanslara doldurur, seansları salonlara yerleştirir."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from app.domain.errors import SchedulingError

SESSION_CAPACITY_MIN = 90
GAP_MIN = 5
SLOT_STARTS = (time(12, 0), time(14, 30), time(17, 0), time(19, 30))


@dataclass(frozen=True)
class ProgrammeFilm:
    id: int
    director: str
    duration_min: int


@dataclass
class Session:
    films: list[ProgrammeFilm] = field(default_factory=list)

    @property
    def minutes(self) -> int:
        return sum(f.duration_min for f in self.films) + GAP_MIN * max(0, len(self.films) - 1)

    def fits(self, film: ProgrammeFilm) -> bool:
        extra = film.duration_min + (GAP_MIN if self.films else 0)
        return self.minutes + extra <= SESSION_CAPACITY_MIN

    @property
    def directors(self) -> set[str]:
        return {f.director.strip().casefold() for f in self.films}


@dataclass(frozen=True)
class Slot:
    film_id: int
    hall: str
    starts_at: datetime
    ends_at: datetime


def pack_sessions(films: list[ProgrammeFilm]) -> list[Session]:
    """First-Fit Decreasing: uzun filmden kısaya, sığdığı ilk seansa koyar."""
    sessions: list[Session] = []
    for film in sorted(films, key=lambda f: (-f.duration_min, f.id)):
        if film.duration_min > SESSION_CAPACITY_MIN:
            raise SchedulingError(f"Film seans süresini aşıyor: {film.id}")
        target = next((s for s in sessions if s.fits(film)), None)
        if target is None:
            target = Session()
            sessions.append(target)
        target.films.append(film)
    return sessions


def build_programme(films: list[ProgrammeFilm], days: list[date], halls: list[str]) -> list[Slot]:
    """Aynı saatte aynı yönetmenin iki filmi farklı salonlarda gösterilmez."""
    free = [(d, t, h) for d in days for t in SLOT_STARTS for h in halls]
    busy: dict[tuple[date, time], set[str]] = {}
    slots: list[Slot] = []
    for session in pack_sessions(films):
        place = next(
            (p for p in free if not busy.get((p[0], p[1]), set()) & session.directors), None
        )
        if place is None:
            raise SchedulingError("Seçki, verilen gün ve salonlara sığmıyor.")
        free.remove(place)
        day, start, hall = place
        busy.setdefault((day, start), set()).update(session.directors)
        cursor = datetime.combine(day, start)
        for film in session.films:
            end = cursor + timedelta(minutes=film.duration_min)
            slots.append(Slot(film.id, hall, cursor, end))
            cursor = end + timedelta(minutes=GAP_MIN)
    return sorted(slots, key=lambda s: (s.starts_at, s.hall))
