"""HTML sayfaları."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy import select

from app.domain.eligibility import FilmDraft
from app.domain.enums import Category, FilmStatus, Role
from app.domain.scoring import WEIGHTS
from app.models import User
from app.security import verify_password
from app.web.deps import Admin, Applicant, Csrf, Db, Juror, MaybeUser, Service, csrf_token

router = APIRouter(default_response_class=HTMLResponse, include_in_schema=False)
templates = Jinja2Templates(directory=Path(__file__).parent.parent / "templates")
TURKEY = timezone(timedelta(hours=3))


def local_time(value: datetime) -> str:
    """SQLite saat dilimini saklamaz; saf (naive) değer UTC kabul edilir."""
    aware = value if value.tzinfo else value.replace(tzinfo=UTC)
    return aware.astimezone(TURKEY).strftime("%d.%m %H:%M")


templates.env.filters["local_time"] = local_time
HOME = {Role.ADMIN: "/yonetim", Role.JUROR: "/juri", Role.APPLICANT: "/basvuru"}
CRITERIA = {
    "story": "Hikâye",
    "directing": "Yönetmenlik",
    "cinematography": "Görüntü",
    "originality": "Özgünlük",
    "sound": "Ses",
}


def render(request: Request, name: str, user: User | None, status: int = 200, **ctx) -> Response:
    base = {
        "user": user,
        "home": HOME.get(user.role, "/") if user else "/",
        "csrf": csrf_token(request),
        "flash": request.session.pop("flash", None),
        "settings": request.app.state.settings,
        "categories": list(Category),
        "statuses": list(FilmStatus),
    }
    return templates.TemplateResponse(request, name, base | ctx, status_code=status)


def go(request: Request, path: str, message: str = "", ok: bool = True) -> RedirectResponse:
    if message:
        request.session["flash"] = {"text": message, "ok": ok}
    return RedirectResponse(path, status_code=303)


@router.head("/", include_in_schema=False)
@router.get("/")
def index(request: Request, user: MaybeUser, service: Service):
    return render(
        request, "index.html", user, screenings=service.programme(), stats=service.stats()
    )


@router.get("/giris")
def login_form(request: Request, user: MaybeUser):
    return go(request, HOME[user.role]) if user else render(request, "login.html", None)


@router.post("/giris", dependencies=[Csrf])
def login(
    request: Request, db: Db, email: Annotated[str, Form()], password: Annotated[str, Form()]
):
    email = email.strip().lower()
    throttle = request.app.state.throttle
    key = f"{request.client.host if request.client else '-'}|{email}"
    if throttle.blocked(key):
        error = "Çok fazla hatalı deneme. Bir dakika sonra tekrar deneyin."
        return render(request, "login.html", None, 429, error=error)
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(password, user.password_hash):
        throttle.fail(key)
        return render(request, "login.html", None, 401, error="E-posta ya da parola hatalı.")
    throttle.reset(key)
    request.session.clear()
    request.session["user_id"] = user.id
    return go(request, HOME[user.role])


@router.post("/cikis", dependencies=[Csrf])
def logout(request: Request):
    request.session.clear()
    return go(request, "/")


# --- başvuran ----------------------------------------------------------------
@router.get("/basvuru")
def my_films(request: Request, user: Applicant, service: Service):
    films = [f for f in service.films() if f.applicant_id == user.id]
    return render(request, "applicant.html", user, films=films)


@router.post("/basvuru", dependencies=[Csrf])
def submit_film(
    request: Request,
    user: Applicant,
    service: Service,
    title: Annotated[str, Form(max_length=160)],
    director: Annotated[str, Form(max_length=120)],
    category: Annotated[Category, Form()],
    duration_min: Annotated[int, Form(ge=0, le=600)],
    production_year: Annotated[int, Form(ge=1900, le=2100)],
    language: Annotated[str, Form(max_length=40)],
    synopsis: Annotated[str, Form(max_length=5000)],
    screener_url: Annotated[str, Form(max_length=500)],
    institution: Annotated[str, Form(max_length=160)] = "",
    has_subtitles: Annotated[bool, Form()] = False,
    rights_confirmed: Annotated[bool, Form()] = False,
):
    draft = FilmDraft(
        title,
        category,
        duration_min,
        production_year,
        language,
        has_subtitles,
        synopsis,
        screener_url,
        rights_confirmed,
    )
    film = service.submit(user, draft, director, institution)
    ok = film.status == FilmStatus.SUBMITTED
    request.app.state.metrics.submissions.labels("uygun" if ok else "uygun_degil").inc()
    text = "Başvurunuz alındı." if ok else "Film uygunluk kurallarından geçemedi."
    return go(request, f"/film/{film.code}", text, ok)


@router.post("/film/{code}/geri-cek", dependencies=[Csrf])
def withdraw(request: Request, code: str, user: Applicant, service: Service):
    service.withdraw(service.film(code), user)
    return go(request, f"/film/{code}", "Film geri çekildi.")


@router.get("/film/{code}")
def film_detail(request: Request, code: str, user: MaybeUser, service: Service):
    film = service.film(code)
    allowed = user is not None and (user.role == Role.ADMIN or film.applicant_id == user.id)
    if not allowed:
        raise HTTPException(404, "Film bulunamadı.")
    result = next((r for f, r in service.results() if f.id == film.id), None)
    show = result if user.role == Role.ADMIN else None
    return render(request, "film.html", user, film=film, result=show)


# --- jüri --------------------------------------------------------------------
@router.get("/juri")
def jury_desk(request: Request, user: Juror, service: Service):
    items = service.assignments_of(user)
    done = sum(a.score is not None for a in items)
    return render(
        request, "jury.html", user, items=items, done=done, criteria=CRITERIA, weights=WEIGHTS
    )


@router.post("/juri/{assignment_id}", dependencies=[Csrf])
def save_score(
    request: Request,
    assignment_id: int,
    user: Juror,
    service: Service,
    story: Annotated[int, Form()],
    directing: Annotated[int, Form()],
    cinematography: Annotated[int, Form()],
    originality: Annotated[int, Form()],
    sound: Annotated[int, Form()],
    comment: Annotated[str, Form(max_length=2000)] = "",
):
    marks = {
        "story": story,
        "directing": directing,
        "cinematography": cinematography,
        "originality": originality,
        "sound": sound,
    }
    saved = service.score(assignment_id, user, marks, comment)
    request.app.state.metrics.scores.inc()
    return go(request, "/juri", f"Puan kaydedildi: {saved.total:.1f}")


# --- yönetim -----------------------------------------------------------------
@router.get("/yonetim")
def dashboard(
    request: Request,
    user: Admin,
    service: Service,
    durum: str = "",
    kategori: str = "",
    q: str = "",
):
    return render(
        request,
        "admin.html",
        user,
        films=service.films(durum, kategori, q),
        stats=service.stats(),
        results=service.results(),
        screenings=service.programme(),
        audit=service.audit_trail(),
        filters={"durum": durum, "kategori": kategori, "q": q},
    )


@router.post("/yonetim/juri-ata", dependencies=[Csrf])
def assign(request: Request, user: Admin, service: Service):
    count = service.assign_jury(user)
    return go(request, "/yonetim", f"{count} film jüriye atandı.")


@router.post("/yonetim/secki", dependencies=[Csrf])
def make_selection(request: Request, user: Admin, service: Service, count: Annotated[int, Form()]):
    chosen = service.select_films(user, count)
    return go(request, "/yonetim", f"Seçki belirlendi: {len(chosen)} film.")


@router.post("/yonetim/program", dependencies=[Csrf])
def make_programme(
    request: Request,
    user: Admin,
    service: Service,
    first_day: Annotated[date, Form()],
    day_count: Annotated[int, Form()],
):
    total = service.make_programme(user, first_day, day_count)
    return go(request, "/yonetim", f"Program hazır: {total} gösterim.")


@router.get("/yonetim/rapor.csv")
def export(user: Admin, service: Service):
    return Response(
        "\ufeff" + service.export_csv(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="perde-rapor.csv"'},
    )
