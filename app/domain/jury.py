"""Jüri ataması: çıkar çatışmasını engeller, iş yükünü dengeler."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.enums import Category
from app.domain.errors import NotEnoughJurorsError


@dataclass(frozen=True)
class JurorInfo:
    id: int
    name: str
    institution: str
    expertise: Category | None = None


@dataclass(frozen=True)
class FilmInfo:
    id: int
    code: str
    director: str
    institution: str
    category: Category


def _same(a: str, b: str) -> bool:
    a, b = a.strip().casefold(), b.strip().casefold()
    return bool(a) and a == b


def has_conflict(juror: JurorInfo, film: FilmInfo) -> bool:
    """Aynı kurumdan ya da filmin yönetmeni olan jüri üyesi o filmi puanlayamaz."""
    return _same(juror.institution, film.institution) or _same(juror.name, film.director)


def assign_jurors(
    films: list[FilmInfo],
    jurors: list[JurorInfo],
    per_film: int,
    initial_load: dict[int, int] | None = None,
) -> dict[int, list[int]]:
    """Her filme `per_film` jüri üyesi atar.

    En az uygun üyesi olan film önce atanır. Üyeler sırayla en az yük, uzmanlık
    uyumu ve kimlik numarasına göre seçilir; sonuç aynı girdi için hep aynıdır.
    """
    load = {j.id: (initial_load or {}).get(j.id, 0) for j in jurors}
    eligible = {f.id: [j for j in jurors if not has_conflict(j, f)] for f in films}
    short = [f.code for f in films if len(eligible[f.id]) < per_film]
    if short:
        raise NotEnoughJurorsError(
            f"Çıkar çatışması olmayan {per_film} jüri üyesi bulunamadı: {', '.join(short)}"
        )

    plan: dict[int, list[int]] = {}
    for film in sorted(films, key=lambda f: (len(eligible[f.id]), f.id)):
        ranked = sorted(
            eligible[film.id],
            key=lambda j: (load[j.id], j.expertise != film.category, j.id),
        )
        chosen = [j.id for j in ranked[:per_film]]
        for juror_id in chosen:
            load[juror_id] += 1
        plan[film.id] = chosen
    return plan
