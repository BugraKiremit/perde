import re
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

PASSWORD = "test-parola"


def make_settings(**over) -> Settings:
    base = {
        "env": "test",
        "database_url": "sqlite://",
        "secret_key": "test",
        "demo_password": PASSWORD,
        "festival_year": date.today().year + 1,
        "deadline": date.today() + timedelta(days=60),
        "seed_demo": True,
    }
    return Settings(**(base | over))


class Browser:
    """Formdaki CSRF anahtarını taşıyan ince test istemcisi."""

    def __init__(self, client: TestClient):
        self.http = client

    def token(self, path: str = "/") -> str:
        return re.search(r'name="csrf" value="([^"]+)"', self.http.get(path).text).group(1)

    def post(self, path: str, page: str = "/", **data):
        return self.http.post(path, data={"csrf": self.token(page), **data})

    def login(self, email: str, password: str = PASSWORD):
        self.http.cookies.clear()
        return self.post("/giris", "/giris", email=email, password=password)


@pytest.fixture
def app():
    return create_app(make_settings())


@pytest.fixture
def browser(app):
    with TestClient(app) as client:
        yield Browser(client)
