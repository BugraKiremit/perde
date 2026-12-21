"""Uygunluk kuralları E1–E8. Her kural saf bir fonksiyondur, veritabanı bilmez."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlparse

from app.domain.enums import Category

MAX_MINUTES: dict[Category, int] = {
    Category.FICTION: 30,
    Category.DOCUMENTARY: 45,
    Category.ANIMATION: 20,
    Category.EXPERIMENTAL: 20,
}
MAX_FILMS_PER_APPLICANT = 2
MAX_AGE_YEARS = 2
SYNOPSIS_RANGE = (50, 1000)


@dataclass(frozen=True)
class FilmDraft:
    title: str
    category: Category
    duration_min: int
    production_year: int
    language: str
    has_subtitles: bool
    synopsis: str
    screener_url: str
    rights_confirmed: bool


@dataclass(frozen=True)
class FestivalContext:
    year: int
    deadline: date
    today: date
    active_films_of_applicant: int = 0


@dataclass(frozen=True)
class RuleResult:
    code: str
    passed: bool
    actual: str
    expected: str
    message: str


RuleFn = Callable[[FilmDraft, FestivalContext], RuleResult]


def _result(code: str, ok: bool, actual: object, expected: str, good: str, bad: str) -> RuleResult:
    return RuleResult(code, ok, str(actual), expected, good if ok else bad)


def duration_rule(f: FilmDraft, _: FestivalContext) -> RuleResult:
    limit = MAX_MINUTES[f.category]
    return _result(
        "E1",
        1 <= f.duration_min <= limit,
        f"{f.duration_min} dk",
        f"1–{limit} dk ({f.category})",
        "Süre kategoriye uygun.",
        "Süre kategori sınırının dışında.",
    )


def year_rule(f: FilmDraft, c: FestivalContext) -> RuleResult:
    oldest = c.year - MAX_AGE_YEARS
    return _result(
        "E2",
        oldest <= f.production_year <= c.year,
        f.production_year,
        f"{oldest}–{c.year}",
        "Yapım yılı uygun.",
        "Yapım yılı kabul aralığının dışında.",
    )


def subtitle_rule(f: FilmDraft, _: FestivalContext) -> RuleResult:
    turkish = f.language.strip().casefold() in {"türkçe", "turkish", "sözsüz"}
    return _result(
        "E3",
        turkish or f.has_subtitles,
        f"{f.language}, altyazı {'var' if f.has_subtitles else 'yok'}",
        "Türkçe/sözsüz ya da Türkçe altyazılı",
        "Dil ve altyazı uygun.",
        "Türkçe olmayan filmde altyazı zorunludur.",
    )


def rights_rule(f: FilmDraft, _: FestivalContext) -> RuleResult:
    return _result(
        "E4",
        f.rights_confirmed,
        "onaylı" if f.rights_confirmed else "onaysız",
        "onaylı",
        "Gösterim hakları onaylandı.",
        "Gösterim hakları onaylanmalıdır.",
    )


def screener_rule(f: FilmDraft, _: FestivalContext) -> RuleResult:
    url = urlparse(f.screener_url.strip())
    return _result(
        "E5",
        url.scheme == "https" and "." in url.netloc,
        url.netloc or "boş",
        "https bağlantısı",
        "İzleme bağlantısı geçerli.",
        "İzleme bağlantısı https ile başlayan geçerli bir adres olmalıdır.",
    )


def synopsis_rule(f: FilmDraft, _: FestivalContext) -> RuleResult:
    low, high = SYNOPSIS_RANGE
    size = len(f.synopsis.strip())
    return _result(
        "E6",
        low <= size <= high,
        f"{size} karakter",
        f"{low}–{high} karakter",
        "Sinopsis uzunluğu uygun.",
        "Sinopsis uzunluğu sınırların dışında.",
    )


def quota_rule(_: FilmDraft, c: FestivalContext) -> RuleResult:
    total = c.active_films_of_applicant + 1
    return _result(
        "E7",
        total <= MAX_FILMS_PER_APPLICANT,
        f"{total}. film",
        f"en fazla {MAX_FILMS_PER_APPLICANT}",
        "Başvuru kotası uygun.",
        "Bir kişi en fazla iki filmle başvurabilir.",
    )


def deadline_rule(_: FilmDraft, c: FestivalContext) -> RuleResult:
    return _result(
        "E8",
        c.today <= c.deadline,
        c.today.isoformat(),
        f"en geç {c.deadline.isoformat()}",
        "Başvuru süresinde yapıldı.",
        "Başvuru süresi doldu.",
    )


RULES: tuple[RuleFn, ...] = (
    duration_rule,
    year_rule,
    subtitle_rule,
    rights_rule,
    screener_rule,
    synopsis_rule,
    quota_rule,
    deadline_rule,
)


def evaluate(film: FilmDraft, ctx: FestivalContext) -> list[RuleResult]:
    """Tüm kuralları çalıştırır; başvuran hepsini birden görsün diye ilk hatada durmaz."""
    return [rule(film, ctx) for rule in RULES]


def is_eligible(results: list[RuleResult]) -> bool:
    return all(r.passed for r in results)
