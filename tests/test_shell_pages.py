"""Product shell: home is not the console, and dispatch codes stay aligned."""

from __future__ import annotations

from fastapi.testclient import TestClient

from resilimes.api.app import create_app
from resilimes.config import HORIZON, Settings
from resilimes.i18n import catalog
from resilimes.smt.simulate import DEVIATION_REASONS


def _client() -> TestClient:
    return TestClient(
        create_app(Settings(mode="mock", fab="sample", horizon=HORIZON, scout_signing_secret="x"))
    )


def test_home_is_the_product_page_and_the_console_moved() -> None:
    client = _client()
    home = client.get("/")
    assert home.status_code == 200
    assert 'src="/assets/shell.js?v=1"' in home.text
    assert 'href="/planning"' in home.text
    assert 'href="/dispatch"' in home.text
    assert 'href="/priority"' in home.text
    assert 'href="/mdm"' in home.text
    assert 'href="/legacy"' in home.text
    assert "panel-recover" not in home.text
    legacy = client.get("/legacy")
    assert legacy.status_code == 200
    assert 'id="panel-recover"' in legacy.text
    for path in ("/planning", "/dispatch", "/priority", "/mdm"):
        assert client.get(path).status_code == 200
        assert 'class="app"' in client.get(path).text


def test_product_aliases_open_the_console_tab() -> None:
    client = _client()
    cases = client.get("/cases", follow_redirects=False)
    assert cases.status_code == 307
    assert cases.headers["location"] == "/legacy?tab=cases"
    quality = client.get("/quality", follow_redirects=False)
    assert quality.headers["location"] == "/legacy?tab=analyze"
    workshop = client.get("/workshop", follow_redirects=False)
    assert workshop.headers["location"] == "/legacy?tab=fab-overview"
    bogus = client.get("/workshop?tab=nope", follow_redirects=False)
    assert bogus.headers["location"] == "/legacy?tab=fab-overview"
    assert "knownTabs" in client.get("/assets/workshop/console/console.js").text
    assert 'id="panel-cases"' in client.get("/legacy").text


def test_dispatch_reason_copy_matches_the_simulator() -> None:
    data = catalog()
    for lang in ("en", "zh", "ja"):
        reasons = data[lang]["shell"]["reasons"]
        assert list(reasons) == list(DEVIATION_REASONS)
        assert all(reasons[code].strip() for code in DEVIATION_REASONS)
