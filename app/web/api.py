"""JSON API ve operasyon uçları (sağlık, hazırlık, metrik)."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.domain.eligibility import FilmDraft, is_eligible
from app.domain.enums import Category
from app.web.deps import Admin, Db, Service

router = APIRouter()


class DraftIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    category: Category
    duration_min: int = Field(ge=0, le=600)
    production_year: int
    language: str = Field(max_length=40)
    has_subtitles: bool = False
    synopsis: str = Field(max_length=5000)
    screener_url: str = Field(max_length=500)
    rights_confirmed: bool = False


class RuleOut(BaseModel):
    code: str
    passed: bool
    actual: str
    expected: str
    message: str


class CheckOut(BaseModel):
    eligible: bool
    rules: list[RuleOut]


class ScreeningOut(BaseModel):
    film: str
    director: str
    hall: str
    starts_at: datetime
    ends_at: datetime


@router.post("/api/eligibility-check", tags=["başvuru"])
def eligibility_check(body: DraftIn, service: Service) -> CheckOut:
    """Başvuru yapmadan ön kontrol. Kayıt oluşturmaz."""
    results = service.check(FilmDraft(**body.model_dump()), None)
    return CheckOut(eligible=is_eligible(results), rules=[RuleOut(**asdict(r)) for r in results])


@router.get("/api/programme", tags=["program"])
def programme(service: Service) -> list[ScreeningOut]:
    return [
        ScreeningOut(
            film=s.film.title,
            director=s.film.director,
            hall=s.hall,
            starts_at=s.starts_at,
            ends_at=s.ends_at,
        )
        for s in service.programme()
    ]


@router.get("/api/stats", tags=["yönetim"])
def stats(_: Admin, service: Service) -> dict:
    return service.stats()


@router.get("/healthz", tags=["operasyon"])
def healthz(request: Request) -> dict:
    """Süreç ayakta mı? Veritabanına bakmaz."""
    s = request.app.state.settings
    return {"status": "ok", "version": s.version, "commit": s.commit[:7]}


@router.get("/readyz", tags=["operasyon"])
def readyz(db: Db):
    """Trafik alabilir mi? Veritabanını yoklar."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        return JSONResponse({"status": "unavailable", "database": "down"}, 503)
    return {"status": "ready", "database": "up"}


@router.get("/metrics", include_in_schema=False)
def metrics(request: Request, service: Service) -> Response:
    m = request.app.state.metrics
    for status, count in service.stats()["by_status"].items():
        m.films.labels(status).set(count)
    return Response(generate_latest(m.registry), media_type=CONTENT_TYPE_LATEST)
