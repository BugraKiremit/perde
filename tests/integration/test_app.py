"""Uçtan uca HTTP testleri: gerçek uygulama, bellek içi SQLite."""

import csv
import io
import json
import logging
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.observability import JsonFormatter
from app.security import LoginThrottle, hash_password, verify_password
from app.web.pages import local_time
from tests.conftest import Browser, make_settings

ADMIN = "yonetim@perde.test"
MARKS = {"story": 8, "directing": 7, "cinematography": 9, "originality": 6, "sound": 7}


def film_form(**over):
    year = make_settings().festival_year
    base = {
        "title": "Yeni Film",
        "director": "Ada Yıldız",
        "institution": "Okul",
        "category": "kurmaca",
        "duration_min": 12,
        "production_year": year,
        "language": "Türkçe",
        "synopsis": "s" * 60,
        "screener_url": "https://izle.perde.test/x",
        "rights_confirmed": "true",
    }
    return base | over


def score_everything(browser):
    """Beş jüri üyesinin tüm atamalarını puanlar."""
    import re

    for i in range(1, 6):
        browser.login(f"juri{i}@perde.test")
        page = browser.http.get("/juri").text
        for n, assignment in enumerate(re.findall(r'action="/juri/(\d+)"', page)):
            marks = MARKS | {"story": 3 + (n + i) % 7}
            assert "Puan kaydedildi" in browser.post(f"/juri/{assignment}", "/juri", **marks).text


def test_operational_endpoints(browser):
    assert browser.http.get("/healthz").json()["status"] == "ok"
    assert browser.http.get("/readyz").json() == {"status": "ready", "database": "up"}
    body = browser.http.get("/metrics").text
    assert 'perde_films{status="başvuruldu"} 8.0' in body
    assert "perde_http_requests_total" in body


def test_readiness_reports_database_failure(app):
    class Broken:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def execute(self, *_):
            raise RuntimeError("bağlantı yok")

    with TestClient(app) as client:
        app.state.session_factory = Broken
        response = client.get("/readyz")
    assert response.status_code == 503


def test_security_headers_and_request_id(browser):
    headers = browser.http.get("/").headers
    assert headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert len(headers["X-Request-ID"]) == 12


def test_anonymous_and_wrong_role_are_blocked(browser):
    r = browser.http.get("/yonetim", follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, "/giris")
    assert browser.http.get("/api/stats").status_code == 401
    browser.login("juri1@perde.test")
    assert browser.http.get("/yonetim").status_code == 403
    assert browser.http.get("/api/stats").status_code == 403


def test_login_errors_throttle_and_logout(browser):
    for _ in range(5):
        assert browser.login(ADMIN, "yanlış").status_code == 401
    assert browser.login(ADMIN).status_code == 429
    assert "Jüri masası" in browser.login("juri1@perde.test").text
    browser.post("/cikis")
    assert browser.http.get("/juri", follow_redirects=False).status_code == 303


def test_post_without_csrf_is_rejected(browser):
    browser.login("yonetmen1@perde.test")
    assert browser.http.post("/basvuru", data=film_form()).status_code == 403


def test_applicant_flow(browser):
    browser.login("yonetmen1@perde.test")
    ok = browser.post("/basvuru", "/basvuru", **film_form())
    assert "Başvurunuz alındı" in ok.text
    third = browser.post("/basvuru", "/basvuru", **film_form(title="Üçüncü"))
    assert "uygunluk kurallarından geçemedi" in third.text
    assert "en fazla iki film" in third.text
    code = ok.url.path.rsplit("/", 1)[-1]
    assert "geri çekildi" in browser.post(f"/film/{code}/geri-cek", "/basvuru").text
    assert browser.post(f"/film/{code}/geri-cek", "/basvuru").status_code == 409


def test_applicant_cannot_touch_others_film(browser):
    code = f"P{make_settings().festival_year % 100}-002"
    browser.login("yonetmen1@perde.test")
    assert browser.http.get(f"/film/{code}").status_code == 404
    assert browser.post(f"/film/{code}/geri-cek", "/basvuru").status_code == 409
    assert browser.http.get("/film/yok").status_code == 404


def test_invalid_form_is_422(browser):
    browser.login("yonetmen1@perde.test")
    bad = film_form(category="reklam")
    assert browser.post("/basvuru", "/basvuru", **bad).status_code == 422


def test_html_is_escaped(browser):
    browser.login("yonetmen1@perde.test")
    page = browser.post("/basvuru", "/basvuru", **film_form(title="<script>x</script>")).text
    assert "<script>x" not in page and "&lt;script&gt;x" in page


def test_eligibility_api(browser):
    form = film_form(rights_confirmed=True)
    form.pop("director"), form.pop("institution")
    good = browser.http.post("/api/eligibility-check", json=form).json()
    assert good["eligible"] and len(good["rules"]) == 8
    bad = browser.http.post("/api/eligibility-check", json=form | {"duration_min": 31}).json()
    assert [r["code"] for r in bad["rules"] if not r["passed"]] == ["E1"]
    assert browser.http.post("/api/eligibility-check", json={}).status_code == 422


def test_full_festival_flow(browser):
    browser.login(ADMIN)
    assert "8 film jüriye atandı" in browser.post("/yonetim/juri-ata", "/yonetim").text
    assert browser.post("/yonetim/juri-ata", "/yonetim").status_code == 409
    blocked = browser.post("/yonetim/secki", "/yonetim", count=5)
    assert blocked.status_code == 409 and "Eksik puan var: 24" in blocked.text

    score_everything(browser)
    browser.login(ADMIN)
    assert browser.post("/yonetim/secki", "/yonetim", count=99).status_code == 409
    assert "Seçki belirlendi: 5 film" in browser.post("/yonetim/secki", "/yonetim", count=5).text
    done = browser.post("/yonetim/program", "/yonetim", first_day="2027-05-07", day_count=2)
    assert "Program hazır: 5 gösterim" in done.text
    assert len(browser.http.get("/api/programme").json()) == 5
    assert browser.http.get("/api/stats").json()["by_status"]["seçkide"] == 5
    ics = browser.http.get("/program.ics")
    assert ics.headers["content-type"].startswith("text/calendar")
    assert ics.text.count("BEGIN:VEVENT") == 5
    assert "/program.ics" in browser.http.get("/").text

    rows = list(csv.reader(io.StringIO(browser.http.get("/yonetim/rapor.csv").text)))
    assert len(rows) == 11
    assert "Jüri sonucu" in browser.http.get(f"/film/{rows[1][0]}").text
    # Program ikinci kez kurulabilir
    again = browser.post("/yonetim/program", "/yonetim", first_day="2027-05-08", day_count=2)
    assert again.status_code == 200


def test_juror_cannot_score_unassigned_or_out_of_range(browser):
    browser.login(ADMIN)
    browser.post("/yonetim/juri-ata", "/yonetim")
    browser.login("juri1@perde.test")
    assert browser.post("/juri/9999", "/juri", **MARKS).status_code == 409
    import re

    mine = re.search(r'action="/juri/(\d+)"', browser.http.get("/juri").text).group(1)
    assert browser.post(f"/juri/{mine}", "/juri", **(MARKS | {"sound": 11})).status_code == 409
    first = browser.post(f"/juri/{mine}", "/juri", **MARKS)
    assert "Puan kaydedildi: 75.5" in first.text
    assert "Puan kaydedildi" in browser.post(f"/juri/{mine}", "/juri", **MARKS).text


def test_admin_guards_and_filters(browser):
    browser.login(ADMIN)
    assert browser.post("/yonetim/secki", "/yonetim", count=1).status_code == 409
    early = browser.post("/yonetim/program", "/yonetim", first_day="2027-05-07", day_count=1)
    assert early.status_code == 409
    long = browser.post("/yonetim/program", "/yonetim", first_day="2027-05-07", day_count=9)
    assert long.status_code == 409
    page = browser.http.get("/yonetim", params={"q": "vapur", "kategori": "kurmaca"}).text
    assert "Son Vapur" in page and "Minik Dev" not in page.split("Son işlemler")[0]


def test_csv_formula_injection_is_neutralised(browser):
    browser.login("yonetmen1@perde.test")
    browser.post("/basvuru", "/basvuru", **film_form(title="=1+1"))
    browser.login(ADMIN)
    assert "'=1+1" in browser.http.get("/yonetim/rapor.csv").text


def test_seed_runs_once_and_can_be_disabled(tmp_path):
    url = f"sqlite:///{tmp_path / 'perde.db'}"
    for _ in range(2):
        with TestClient(create_app(make_settings(database_url=url))) as client:
            assert 'status="uygun değil"} 2.0' in client.get("/metrics").text
    with TestClient(create_app(make_settings(seed_demo=False))) as client:
        assert "0 film başvurdu" in client.get("/").text
        assert Browser(client).login(ADMIN).status_code == 401


def test_passwords_and_throttle_window():
    stored = hash_password("gizli")
    assert "gizli" not in stored and verify_password("gizli", stored)
    assert not verify_password("başka", stored)
    throttle = LoginThrottle(limit=2, window_seconds=10)
    throttle.fail("a", now=0), throttle.fail("a", now=1)
    assert throttle.blocked("a", now=5) and not throttle.blocked("a", now=12)


@pytest.mark.parametrize("with_error", [False, True])
def test_json_log_format(with_error):
    exc = None
    if with_error:
        try:
            raise ValueError("örnek")
        except ValueError as e:
            exc = (type(e), e, e.__traceback__)
    record = logging.LogRecord("perde", logging.INFO, __file__, 1, "merhaba", None, exc)
    record.request_id = "abc"
    data = json.loads(JsonFormatter().format(record))
    assert data["message"] == "merhaba" and data["request_id"] == "abc"
    assert ("exception" in data) is with_error


def test_audit_times_are_shown_in_turkey_time():
    assert local_time(datetime(2026, 12, 21, 22, 30)) == "22.12 01:30"
    assert local_time(datetime(2026, 12, 21, 9, 0, tzinfo=UTC)) == "21.12 12:00"


def test_uptime_probes_may_use_head(browser):
    for path in ("/", "/healthz", "/readyz"):
        reply = browser.http.head(path)
        assert reply.status_code == 200 and reply.content == b"", path
