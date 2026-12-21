"""Ağırlıklı puanlama, jüri dengeleme (z-skoru) ve sıralama."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from statistics import fmean, pstdev

from app.domain.errors import ValidationError

WEIGHTS: dict[str, float] = {
    "story": 0.30,
    "directing": 0.25,
    "cinematography": 0.20,
    "originality": 0.15,
    "sound": 0.10,
}
MIN_SCORES_TO_NORMALIZE = 3
DISPUTE_SPREAD = 25.0


@dataclass(frozen=True)
class RawScore:
    film_id: int
    juror_id: int
    value: float


@dataclass(frozen=True)
class FilmResult:
    film_id: int
    raw_mean: float
    final: float
    spread: float
    disputed: bool
    votes: int
    rank: int = 0


def weighted_total(marks: dict[str, int]) -> float:
    """1–10 arası beş ölçütü 0–100 ölçeğinde tek puana çevirir."""
    if set(marks) != set(WEIGHTS):
        raise ValidationError("Beş ölçütün tamamı puanlanmalıdır.")
    if any(not 1 <= v <= 10 for v in marks.values()):
        raise ValidationError("Puanlar 1 ile 10 arasında olmalıdır.")
    return round(sum(WEIGHTS[k] * v for k, v in marks.items()) * 10, 2)


def normalize(scores: list[RawScore]) -> dict[tuple[int, int], float]:
    """Sert ya da cömert jüri üyelerini ortak ölçeğe taşır.

    Üyenin puanı kendi ortalamasından sapmasına göre z-skoruna çevrilir, sonra
    tüm jürinin ortalaması ve standart sapmasıyla 0–100 ölçeğine geri taşınır.
    Üçten az puan veren ya da hep aynı puanı veren üyede ham puan korunur.
    """
    if not scores:
        return {}
    values = [s.value for s in scores]
    overall_mean, overall_sd = fmean(values), pstdev(values)
    by_juror: dict[int, list[float]] = defaultdict(list)
    for s in scores:
        by_juror[s.juror_id].append(s.value)

    out: dict[tuple[int, int], float] = {}
    for s in scores:
        own = by_juror[s.juror_id]
        sd = pstdev(own)
        if len(own) < MIN_SCORES_TO_NORMALIZE or sd == 0:
            out[(s.film_id, s.juror_id)] = s.value
            continue
        z = (s.value - fmean(own)) / sd
        out[(s.film_id, s.juror_id)] = min(100.0, max(0.0, overall_mean + z * overall_sd))
    return out


def rank_films(scores: list[RawScore]) -> list[FilmResult]:
    """Filmleri dengelenmiş puana göre sıralar; eşitlikte ham ortalama belirler."""
    adjusted = normalize(scores)
    raw: dict[int, list[float]] = defaultdict(list)
    norm: dict[int, list[float]] = defaultdict(list)
    for s in scores:
        raw[s.film_id].append(s.value)
        norm[s.film_id].append(adjusted[(s.film_id, s.juror_id)])

    results = [
        FilmResult(
            film_id=fid,
            raw_mean=round(fmean(vals), 2),
            final=round(fmean(norm[fid]), 2),
            spread=round(max(vals) - min(vals), 2),
            disputed=max(vals) - min(vals) >= DISPUTE_SPREAD,
            votes=len(vals),
        )
        for fid, vals in raw.items()
    ]
    results.sort(key=lambda r: (-r.final, -r.raw_mean, r.film_id))
    return [
        FilmResult(r.film_id, r.raw_mean, r.final, r.spread, r.disputed, r.votes, i)
        for i, r in enumerate(results, start=1)
    ]
