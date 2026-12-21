"""Demo verisi. Tüm kişi, kurum ve filmler kurmacadır."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain.eligibility import FilmDraft
from app.domain.enums import Category as C
from app.domain.enums import Role
from app.models import User
from app.security import hash_password
from app.services.festival import FestivalService

JURY = [
    ("juri1@perde.test", "Selin Aras", "Marmara Sinema Atölyesi", C.FICTION),
    ("juri2@perde.test", "Mert Dağlı", "Ege Belgesel Birliği", C.DOCUMENTARY),
    ("juri3@perde.test", "Derya Koç", "Çizgi Animasyon Evi", C.ANIMATION),
    ("juri4@perde.test", "Onur Yalın", "Bağımsız Kurgu Kolektifi", C.EXPERIMENTAL),
    ("juri5@perde.test", "Ece Tuna", "Boğaz Film Okulu", C.FICTION),
]
FILMS = [
    ("Son Vapur", "Ada Yıldız", "Boğaz Film Okulu", C.FICTION, 18, "Türkçe", False),
    ("Tuz", "Kerem Acar", "Ege Belgesel Birliği", C.DOCUMENTARY, 42, "Türkçe", False),
    ("Kâğıt Şehir", "Nil Ergin", "Çizgi Animasyon Evi", C.ANIMATION, 9, "Sözsüz", False),
    ("Yankı Odası", "Baran Tek", "Kuzey Sanat Akademisi", C.EXPERIMENTAL, 12, "Sözsüz", False),
    ("Beşinci Kat", "Lara Demir", "Kuzey Sanat Akademisi", C.FICTION, 24, "Türkçe", False),
    ("The Long Tide", "Tom Hale", "Harbour Film School", C.FICTION, 27, "İngilizce", True),
    ("Rüzgârın Defteri", "İpek Sönmez", "Marmara Sinema Atölyesi", C.DOCUMENTARY, 35, "Türkçe", 0),
    ("Minik Dev", "Arda Kaya", "Güney Animasyon Kulübü", C.ANIMATION, 14, "Türkçe", False),
    ("Gece Mesaisi", "Zeynep Ulu", "Güney Medya Lisesi", C.FICTION, 38, "Türkçe", False),
    ("Silent Rooms", "Mia Berg", "Nord Film Lab", C.EXPERIMENTAL, 15, "İngilizce", False),
]


def seed_demo(db: Session, settings: Settings) -> bool:
    """Veritabanı boşsa demo kullanıcıları ve başvuruları ekler."""
    if db.scalar(select(User.id).limit(1)) is not None:
        return False
    pw = hash_password(settings.demo_password)
    db.add(
        User(
            email="yonetim@perde.test", name="Festival Yönetimi", role=Role.ADMIN, password_hash=pw
        )
    )
    for email, name, inst, exp in JURY:
        db.add(
            User(
                email=email,
                name=name,
                institution=inst,
                role=Role.JUROR,
                expertise=exp,
                password_hash=pw,
            )
        )
    applicants = [
        User(
            email=f"yonetmen{i}@perde.test",
            name=film[1],
            institution=film[2],
            role=Role.APPLICANT,
            password_hash=pw,
        )
        for i, film in enumerate(FILMS, 1)
    ]
    db.add_all(applicants)
    db.flush()
    service = FestivalService(db, settings)
    day = settings.deadline - timedelta(days=30)
    for i, (user, row) in enumerate(zip(applicants, FILMS, strict=True), 1):
        title, director, inst, cat, minutes, lang, subs = row
        draft = FilmDraft(
            title=title,
            category=cat,
            duration_min=minutes,
            production_year=settings.festival_year - 1,
            language=lang,
            has_subtitles=bool(subs),
            synopsis=f"“{title}”, demo amacıyla yazılmış kurmaca bir başvurudur. "
            "Filmdeki kişi ve kurumların gerçekle ilgisi yoktur.",
            screener_url=f"https://izle.perde.test/{i}",
            rights_confirmed=True,
        )
        service.submit(user, draft, director, inst, today=day)
    db.commit()
    return True
