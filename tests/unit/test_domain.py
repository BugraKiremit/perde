"""Alan kurallarının birim testleri (veritabanı ve HTTP yok)."""

from dataclasses import replace
from datetime import date

import pytest

from app.domain import eligibility as el
from app.domain.enums import Category, FilmStatus
from app.domain.errors import (
    InvalidTransitionError,
    NotEnoughJurorsError,
    SchedulingError,
    ValidationError,
)
from app.domain.jury import FilmInfo, JurorInfo, assign_jurors, has_conflict
from app.domain.programme import ProgrammeFilm, build_programme, pack_sessions
from app.domain.scoring import RawScore, normalize, rank_films, weighted_total
from app.domain.state_machine import ensure_transition

CTX = el.FestivalContext(year=2027, deadline=date(2027, 3, 1), today=date(2027, 1, 10))
FILM = el.FilmDraft(
    title="Kıyı",
    category=Category.FICTION,
    duration_min=18,
    production_year=2026,
    language="Türkçe",
    has_subtitles=False,
    synopsis="x" * 50,
    screener_url="https://vimeo.com/123",
    rights_confirmed=True,
)


def failed(film=FILM, ctx=CTX):
    return [r.code for r in el.evaluate(film, ctx) if not r.passed]


def test_valid_film_passes_all_eight_rules():
    results = el.evaluate(FILM, CTX)
    assert [r.code for r in results] == [f"E{i}" for i in range(1, 9)]
    assert el.is_eligible(results)


@pytest.mark.parametrize(
    ("category", "minutes", "ok"),
    [
        (Category.FICTION, 30, True),
        (Category.FICTION, 31, False),
        (Category.DOCUMENTARY, 45, True),
        (Category.DOCUMENTARY, 46, False),
        (Category.ANIMATION, 20, True),
        (Category.ANIMATION, 21, False),
        (Category.EXPERIMENTAL, 0, False),
        (Category.EXPERIMENTAL, 1, True),
    ],
)
def test_duration_boundaries(category, minutes, ok):
    film = replace(FILM, category=category, duration_min=minutes)
    assert (failed(film) == []) is ok


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"production_year": 2024}, "E2"),
        ({"production_year": 2028}, "E2"),
        ({"language": "İngilizce"}, "E3"),
        ({"rights_confirmed": False}, "E4"),
        ({"screener_url": "http://vimeo.com/1"}, "E5"),
        ({"screener_url": "https://"}, "E5"),
        ({"synopsis": "x" * 49}, "E6"),
        ({"synopsis": "x" * 1001}, "E6"),
    ],
)
def test_single_rule_failures(change, code):
    assert failed(replace(FILM, **change)) == [code]


def test_foreign_language_with_subtitles_is_accepted():
    assert failed(replace(FILM, language="Fransızca", has_subtitles=True)) == []


def test_quota_and_deadline():
    assert failed(ctx=replace(CTX, active_films_of_applicant=1)) == []
    assert failed(ctx=replace(CTX, active_films_of_applicant=2)) == ["E7"]
    assert failed(ctx=replace(CTX, today=date(2027, 3, 1))) == []
    assert failed(ctx=replace(CTX, today=date(2027, 3, 2))) == ["E8"]


def test_all_failures_are_reported_together():
    bad = replace(FILM, duration_min=99, rights_confirmed=False, synopsis="kısa")
    assert failed(bad) == ["E1", "E4", "E6"]


def juror(i, inst="Kurum", name=None, exp=None):
    return JurorInfo(i, name or f"Jüri {i}", inst, exp)


def film(i, inst="Okul", director="Yönetmen", cat=Category.FICTION):
    return FilmInfo(i, f"F{i}", director, inst, cat)


def test_conflict_by_institution_and_by_director():
    assert has_conflict(juror(1, inst=" beykoz "), film(1, inst="Beykoz"))
    assert has_conflict(juror(1, name="Ada Su"), film(1, director="ada su"))
    assert not has_conflict(juror(1, inst=""), film(1, inst=""))


def test_assignment_balances_load_and_avoids_conflicts():
    jurors = [juror(1, "A"), juror(2, "B"), juror(3, "C"), juror(4, "D")]
    films = [film(i, inst="A" if i == 1 else "Z") for i in range(1, 5)]
    plan = assign_jurors(films, jurors, 3)
    assert 1 not in plan[1]
    assert all(len(set(v)) == 3 for v in plan.values())
    loads = [sum(j.id in v for v in plan.values()) for j in jurors]
    assert max(loads) - min(loads) <= 1


def test_assignment_prefers_expertise_when_load_is_equal():
    jurors = [juror(1), juror(2, exp=Category.ANIMATION)]
    plan = assign_jurors([film(1, cat=Category.ANIMATION)], jurors, 1)
    assert plan == {1: [2]}


def test_assignment_fails_when_conflicts_leave_too_few():
    with pytest.raises(NotEnoughJurorsError, match="F1"):
        assign_jurors([film(1, inst="A")], [juror(1, "A"), juror(2, "B")], 2)


def test_weighted_total_limits():
    marks = dict.fromkeys(("story", "directing", "cinematography", "originality", "sound"), 10)
    assert weighted_total(marks) == 100
    assert weighted_total({**marks, "story": 5}) == 85
    with pytest.raises(ValidationError):
        weighted_total({**marks, "sound": 11})
    with pytest.raises(ValidationError):
        weighted_total({"story": 5})


def test_normalization_removes_harsh_juror_effect():
    generous = [RawScore(f, 1, v) for f, v in ((1, 90), (2, 80), (3, 70))]
    harsh = [RawScore(f, 2, v) for f, v in ((1, 50), (2, 40), (3, 30))]
    adj = normalize(generous + harsh)
    for f in (1, 2, 3):
        assert adj[(f, 1)] == pytest.approx(adj[(f, 2)])


def test_normalization_keeps_raw_for_few_or_flat_scores():
    few = [RawScore(1, 1, 60), RawScore(2, 1, 80)]
    flat = [RawScore(f, 2, 70) for f in (1, 2, 3)]
    adj = normalize(few + flat)
    assert adj[(1, 1)] == 60
    assert adj[(3, 2)] == 70
    assert normalize([]) == {}


def test_ranking_and_dispute_flag():
    scores = [RawScore(1, 1, 90), RawScore(1, 2, 60), RawScore(2, 1, 80), RawScore(2, 2, 78)]
    ranked = rank_films(scores)
    assert [(r.rank, r.film_id) for r in ranked] == [(1, 2), (2, 1)]
    assert ranked[1].disputed and not ranked[0].disputed


def test_sessions_respect_capacity():
    films = [ProgrammeFilm(i, f"Y{i}", m) for i, m in enumerate((45, 30, 30, 20, 20, 15, 10), 1)]
    sessions = pack_sessions(films)
    assert all(s.minutes <= 90 for s in sessions)
    assert sum(len(s.films) for s in sessions) == len(films)


def test_programme_has_no_hall_overlap_and_no_director_clash():
    films = [ProgrammeFilm(1, "Ada", 45), ProgrammeFilm(2, "Ada", 44), ProgrammeFilm(3, "Can", 45)]
    slots = build_programme(films, [date(2027, 5, 7)], ["Salon 1", "Salon 2"])
    ada = sorted((s for s in slots if s.film_id in (1, 2)), key=lambda s: s.starts_at)
    assert ada[0].ends_at <= ada[1].starts_at
    for a in slots:
        for b in slots:
            if a.film_id < b.film_id and a.hall == b.hall:
                assert a.ends_at <= b.starts_at or b.ends_at <= a.starts_at


def test_programme_rejects_overflow():
    films = [ProgrammeFilm(i, f"Y{i}", 60) for i in range(5)]
    with pytest.raises(SchedulingError):
        build_programme(films, [date(2027, 5, 7)], ["Salon 1"])
    with pytest.raises(SchedulingError):
        pack_sessions([ProgrammeFilm(1, "Y", 91)])


def test_state_machine():
    ensure_transition(FilmStatus.SUBMITTED, FilmStatus.IN_REVIEW)
    with pytest.raises(InvalidTransitionError):
        ensure_transition(FilmStatus.REJECTED, FilmStatus.SELECTED)
