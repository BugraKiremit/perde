"""Alan (domain) sabitleri."""

from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"
    JUROR = "juror"
    APPLICANT = "applicant"


class Category(StrEnum):
    FICTION = "kurmaca"
    DOCUMENTARY = "belgesel"
    ANIMATION = "animasyon"
    EXPERIMENTAL = "deneysel"


class FilmStatus(StrEnum):
    SUBMITTED = "başvuruldu"
    INELIGIBLE = "uygun değil"
    IN_REVIEW = "jüride"
    SELECTED = "seçkide"
    REJECTED = "elendi"
    WITHDRAWN = "geri çekildi"
