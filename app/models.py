"""Veri modeli (SQLAlchemy 2)."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def now() -> datetime:
    return datetime.now(UTC)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    institution: Mapped[str] = mapped_column(String(160), default="")
    role: Mapped[str] = mapped_column(String(20))
    expertise: Mapped[str | None] = mapped_column(String(20))
    password_hash: Mapped[str] = mapped_column(String(200))


class Film(Base):
    __tablename__ = "films"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(12), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(160))
    director: Mapped[str] = mapped_column(String(120))
    institution: Mapped[str] = mapped_column(String(160), default="")
    category: Mapped[str] = mapped_column(String(20))
    duration_min: Mapped[int]
    production_year: Mapped[int]
    language: Mapped[str] = mapped_column(String(40))
    has_subtitles: Mapped[bool]
    synopsis: Mapped[str] = mapped_column(Text)
    screener_url: Mapped[str] = mapped_column(String(500))
    rights_confirmed: Mapped[bool]
    status: Mapped[str] = mapped_column(String(20), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    applicant_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    applicant: Mapped[User] = relationship()
    checks: Mapped[list[EligibilityCheck]] = relationship(
        cascade="all, delete-orphan", order_by="EligibilityCheck.code"
    )
    assignments: Mapped[list[Assignment]] = relationship(
        back_populates="film", cascade="all, delete-orphan"
    )
    screening: Mapped[Screening | None] = relationship(
        back_populates="film", cascade="all, delete-orphan"
    )


class EligibilityCheck(Base):
    __tablename__ = "eligibility_checks"

    id: Mapped[int] = mapped_column(primary_key=True)
    film_id: Mapped[int] = mapped_column(ForeignKey("films.id"))
    code: Mapped[str] = mapped_column(String(4))
    passed: Mapped[bool]
    actual: Mapped[str] = mapped_column(String(200))
    expected: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(String(300))


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (UniqueConstraint("film_id", "juror_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    film_id: Mapped[int] = mapped_column(ForeignKey("films.id"))
    juror_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)

    film: Mapped[Film] = relationship(back_populates="assignments")
    juror: Mapped[User] = relationship()
    score: Mapped[Score | None] = relationship(
        back_populates="assignment", cascade="all, delete-orphan"
    )


class Score(Base):
    __tablename__ = "scores"
    __table_args__ = (CheckConstraint("total BETWEEN 0 AND 100"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id"), unique=True)
    story: Mapped[int]
    directing: Mapped[int]
    cinematography: Mapped[int]
    originality: Mapped[int]
    sound: Mapped[int]
    total: Mapped[float]
    comment: Mapped[str] = mapped_column(Text, default="")
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    assignment: Mapped[Assignment] = relationship(back_populates="score")


class Screening(Base):
    __tablename__ = "screenings"

    id: Mapped[int] = mapped_column(primary_key=True)
    film_id: Mapped[int] = mapped_column(ForeignKey("films.id"), unique=True)
    hall: Mapped[str] = mapped_column(String(40))
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]

    film: Mapped[Film] = relationship(back_populates="screening")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    actor: Mapped[str] = mapped_column(String(254))
    action: Mapped[str] = mapped_column(String(60))
    target: Mapped[str] = mapped_column(String(60), default="")
    detail: Mapped[str] = mapped_column(String(400), default="")
