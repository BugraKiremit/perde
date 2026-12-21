"""İstek başına bağımlılıklar: veritabanı oturumu, kullanıcı, rol, CSRF."""

from __future__ import annotations

import hmac
import secrets
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Form, HTTPException, Request
from sqlalchemy.orm import Session

from app.domain.enums import Role
from app.models import User
from app.services.festival import FestivalService


class LoginRequired(Exception):
    pass


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


Db = Annotated[Session, Depends(get_db)]


def get_service(request: Request, db: Db) -> FestivalService:
    return FestivalService(db, request.app.state.settings)


Service = Annotated[FestivalService, Depends(get_service)]


def current_user(request: Request, db: Db) -> User | None:
    user_id = request.session.get("user_id")
    return db.get(User, user_id) if user_id else None


def require(role: Role):
    def dependency(user: Annotated[User | None, Depends(current_user)]) -> User:
        if user is None:
            raise LoginRequired
        if user.role != role:
            raise HTTPException(403, "Bu sayfa için yetkiniz yok.")
        return user

    return dependency


MaybeUser = Annotated[User | None, Depends(current_user)]
Admin = Annotated[User, Depends(require(Role.ADMIN))]
Juror = Annotated[User, Depends(require(Role.JUROR))]
Applicant = Annotated[User, Depends(require(Role.APPLICANT))]


def csrf_token(request: Request) -> str:
    return request.session.setdefault("csrf", secrets.token_urlsafe(24))


def check_csrf(request: Request, csrf: Annotated[str, Form()] = "") -> None:
    expected = request.session.get("csrf", "")
    if not expected or not hmac.compare_digest(expected.encode(), csrf.encode()):
        raise HTTPException(403, "Form süresi doldu, sayfayı yenileyip tekrar deneyin.")


Csrf = Depends(check_csrf)
