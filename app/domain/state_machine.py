"""Başvuru durum makinesi: hangi durumdan hangisine geçilebilir."""

from app.domain.enums import FilmStatus as S
from app.domain.errors import InvalidTransitionError

TRANSITIONS: dict[S, frozenset[S]] = {
    S.SUBMITTED: frozenset({S.IN_REVIEW, S.WITHDRAWN}),
    S.IN_REVIEW: frozenset({S.SELECTED, S.REJECTED, S.WITHDRAWN}),
    S.SELECTED: frozenset({S.WITHDRAWN}),
    S.REJECTED: frozenset(),
    S.INELIGIBLE: frozenset(),
    S.WITHDRAWN: frozenset(),
}


def ensure_transition(current: S, target: S) -> None:
    """Geçiş yasaksa InvalidTransitionError fırlatır."""
    if target not in TRANSITIONS[current]:
        raise InvalidTransitionError(f"'{current}' durumundan '{target}' durumuna geçilemez.")
