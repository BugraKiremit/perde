"""Uygulama servisleri: alan kurallarını veritabanıyla birleştirir."""

from __future__ import annotations

import csv
import io
import logging
from collections import Counter
from dataclasses import asdict
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings
from app.domain import eligibility as el
from app.domain.enums import Category, FilmStatus, Role
from app.domain.errors import NotAllowedError, NotFoundError, ValidationError
from app.domain.jury import FilmInfo, JurorInfo, assign_jurors
from app.domain.programme import ProgrammeFilm, build_programme
from app.domain.scoring import FilmResult, RawScore, rank_films, weighted_total
from app.domain.state_machine import ensure_transition
from app.models import Assignment, AuditLog, EligibilityCheck, Film, Score, Screening, User

log = logging.getLogger("perde.festival")
CLOSED = {FilmStatus.WITHDRAWN, FilmStatus.INELIGIBLE}
HALLS = ["Salon 1", "Salon 2"]


class FestivalService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    # --- ortak ---------------------------------------------------------------
    def audit(self, actor: str, action: str, target: str = "", detail: str = "") -> None:
        self.db.add(AuditLog(actor=actor, action=action, target=target, detail=detail[:400]))
        # E-posta kişisel veridir: denetim tablosunda kalır, stdout loguna yazılmaz.
        log.info(action, extra={"event": action, "target": target})

    def film(self, code: str) -> Film:
        film = self.db.scalar(select(Film).where(Film.code == code))
        if film is None:
            raise NotFoundError("Film bulunamadı.")
        return film

    def _move(self, film: Film, target: FilmStatus) -> None:
        ensure_transition(FilmStatus(film.status), target)
        film.status = target

    # --- F1: başvuru ve uygunluk --------------------------------------------
    def check(self, draft: el.FilmDraft, applicant: User | None, today: date | None = None):
        active = 0
        if applicant is not None:
            active = self.db.scalar(
                select(func.count(Film.id)).where(
                    Film.applicant_id == applicant.id, Film.status.not_in(CLOSED)
                )
            )
        ctx = el.FestivalContext(
            self.settings.festival_year, self.settings.deadline, today or date.today(), active
        )
        return el.evaluate(draft, ctx)

    def submit(
        self,
        applicant: User,
        draft: el.FilmDraft,
        director: str,
        institution: str,
        today: date | None = None,
    ) -> Film:
        if not draft.title.strip() or not director.strip():
            raise ValidationError("Film adı ve yönetmen boş bırakılamaz.")
        results = self.check(draft, applicant, today)
        ok = el.is_eligible(results)
        number = (self.db.scalar(select(func.max(Film.id))) or 0) + 1
        values = asdict(draft) | {"title": draft.title.strip(), "category": draft.category.value}
        film = Film(
            **values,
            code=f"P{self.settings.festival_year % 100}-{number:03d}",
            director=director.strip(),
            institution=institution.strip(),
            applicant_id=applicant.id,
            status=FilmStatus.SUBMITTED if ok else FilmStatus.INELIGIBLE,
            checks=[EligibilityCheck(**asdict(r)) for r in results],
        )
        self.db.add(film)
        failed = ", ".join(r.code for r in results if not r.passed)
        self.audit(applicant.email, "film.submitted", film.code, failed or "uygun")
        self.db.commit()
        return film

    def withdraw(self, film: Film, user: User) -> None:
        if film.applicant_id != user.id:
            raise NotAllowedError("Yalnızca kendi filminizi geri çekebilirsiniz.")
        self._move(film, FilmStatus.WITHDRAWN)
        film.screening = None
        self.audit(user.email, "film.withdrawn", film.code)
        self.db.commit()

    # --- F2: jüri ataması ----------------------------------------------------
    def assign_jury(self, actor: User) -> int:
        films = list(
            self.db.scalars(
                select(Film).where(Film.status == FilmStatus.SUBMITTED).order_by(Film.id)
            )
        )
        if not films:
            raise ValidationError("Jüriye atanacak yeni film yok.")
        jurors = list(self.db.scalars(select(User).where(User.role == Role.JUROR)))
        load = dict(
            self.db.execute(
                select(Assignment.juror_id, func.count()).group_by(Assignment.juror_id)
            ).all()
        )
        plan = assign_jurors(
            [
                FilmInfo(f.id, f.code, f.director, f.institution, Category(f.category))
                for f in films
            ],
            [
                JurorInfo(
                    j.id, j.name, j.institution, Category(j.expertise) if j.expertise else None
                )
                for j in jurors
            ],
            self.settings.jurors_per_film,
            load,
        )
        for film in films:
            film.assignments = [Assignment(juror_id=j) for j in plan[film.id]]
            self._move(film, FilmStatus.IN_REVIEW)
        self.audit(actor.email, "jury.assigned", "", f"{len(films)} film")
        self.db.commit()
        return len(films)

    # --- F3: puanlama --------------------------------------------------------
    def assignments_of(self, juror: User) -> list[Assignment]:
        return list(
            self.db.scalars(
                select(Assignment)
                .join(Film)
                .where(Assignment.juror_id == juror.id, Film.status != FilmStatus.WITHDRAWN)
                .options(selectinload(Assignment.film), selectinload(Assignment.score))
                .order_by(Film.code)
            )
        )

    def score(
        self, assignment_id: int, juror: User, marks: dict[str, int], comment: str = ""
    ) -> Score:
        item = self.db.get(Assignment, assignment_id)
        if item is None or item.juror_id != juror.id:
            raise NotAllowedError("Bu film size atanmamış.")
        if item.film.status != FilmStatus.IN_REVIEW:
            raise NotAllowedError("Bu filmin puanlaması kapandı.")
        total = weighted_total(marks)
        if item.score is None:
            item.score = Score(**marks, total=total, comment=comment.strip())
        else:
            for key, value in marks.items():
                setattr(item.score, key, value)
            item.score.total, item.score.comment = total, comment.strip()
        self.audit(juror.email, "score.saved", item.film.code)
        self.db.commit()
        return item.score

    # --- F4: sıralama, seçki, program ----------------------------------------
    def results(self) -> list[tuple[Film, FilmResult]]:
        rows = self.db.execute(
            select(Assignment.film_id, Assignment.juror_id, Score.total)
            .join(Score)
            .join(Film, Film.id == Assignment.film_id)
            .where(Film.status != FilmStatus.WITHDRAWN)
        ).all()
        films = {f.id: f for f in self.db.scalars(select(Film))}
        return [(films[r.film_id], r) for r in rank_films([RawScore(*row) for row in rows])]

    def missing_scores(self) -> int:
        return self.db.scalar(
            select(func.count(Assignment.id))
            .join(Film)
            .outerjoin(Score)
            .where(Film.status == FilmStatus.IN_REVIEW, Score.id.is_(None))
        )

    def select_films(self, actor: User, count: int) -> list[Film]:
        in_review = [(f, r) for f, r in self.results() if f.status == FilmStatus.IN_REVIEW]
        if self.missing_scores():
            raise ValidationError(f"Eksik puan var: {self.missing_scores()} değerlendirme.")
        if not in_review:
            raise ValidationError("Seçilecek film yok.")
        if not 1 <= count <= len(in_review):
            raise ValidationError(f"Seçki sayısı 1 ile {len(in_review)} arasında olmalıdır.")
        chosen = [f for f, _ in in_review[:count]]
        for film, _ in in_review:
            self._move(film, FilmStatus.SELECTED if film in chosen else FilmStatus.REJECTED)
        self.audit(actor.email, "selection.made", "", f"{count} film")
        self.db.commit()
        return chosen

    def make_programme(self, actor: User, first_day: date, day_count: int) -> int:
        if not 1 <= day_count <= 7:
            raise ValidationError("Gün sayısı 1 ile 7 arasında olmalıdır.")
        films = list(self.db.scalars(select(Film).where(Film.status == FilmStatus.SELECTED)))
        if not films:
            raise ValidationError("Önce seçkiyi belirleyin.")
        slots = build_programme(
            [ProgrammeFilm(f.id, f.director, f.duration_min) for f in films],
            [first_day + timedelta(days=i) for i in range(day_count)],
            HALLS,
        )
        by_id = {f.id: f for f in films}
        for film in films:
            film.screening = None
        self.db.flush()
        for s in slots:
            by_id[s.film_id].screening = Screening(
                hall=s.hall, starts_at=s.starts_at, ends_at=s.ends_at
            )
        self.audit(actor.email, "programme.built", "", f"{len(slots)} gösterim")
        self.db.commit()
        return len(slots)

    def programme(self) -> list[Screening]:
        return list(
            self.db.scalars(
                select(Screening)
                .options(selectinload(Screening.film))
                .order_by(Screening.starts_at, Screening.hall)
            )
        )

    # --- F5: raporlama -------------------------------------------------------
    def films(self, status: str = "", category: str = "", query: str = "") -> list[Film]:
        stmt = select(Film).order_by(Film.code)
        if status:
            stmt = stmt.where(Film.status == status)
        if category:
            stmt = stmt.where(Film.category == category)
        if query:
            stmt = stmt.where(
                Film.title.icontains(query, autoescape=True)
                | Film.director.icontains(query, autoescape=True)
            )
        return list(self.db.scalars(stmt))

    def stats(self) -> dict:
        films = list(self.db.scalars(select(Film)))
        failures = Counter(
            self.db.scalars(select(EligibilityCheck.code).where(EligibilityCheck.passed.is_(False)))
        )
        return {
            "total": len(films),
            "by_status": {s.value: sum(f.status == s for f in films) for s in FilmStatus},
            "by_category": {c.value: sum(f.category == c for f in films) for c in Category},
            "failed_rules": dict(sorted(failures.items())),
            "missing_scores": self.missing_scores(),
        }

    def export_csv(self) -> str:
        results = {f.id: r for f, r in self.results()}
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(
            ["Kod", "Film", "Yönetmen", "Kategori", "Süre", "Durum"]
            + ["Sıra", "Ham ortalama", "Dengeli puan", "Puan farkı"]
        )
        for f in self.films():
            r = results.get(f.id)
            tail = [r.rank, r.raw_mean, r.final, r.spread] if r else ["", "", "", ""]
            cells = [f.code, f.title, f.director, f.category, f.duration_min, f.status]
            writer.writerow([_safe_cell(c) for c in cells] + tail)
        return out.getvalue()

    def audit_trail(self, limit: int = 15) -> list[AuditLog]:
        return list(self.db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)))


def _safe_cell(value: object) -> object:
    """Excel'de formül olarak çalışabilecek hücreleri etkisizleştirir (CSV injection)."""
    if isinstance(value, str) and value[:1] in {"=", "+", "-", "@"}:
        return "'" + value
    return value
