import re

import pytest
from fastapi.testclient import TestClient

from api.app import app_generator
from api.cors import ALLOWED_HOSTS_ENV, allowed_origin_regex, configured_hosts, own_hosts

ORIGIN_ON_HUB = "http://192.168.1.20:8080"


@pytest.fixture(autouse=True)
def web_dir(tmp_path, monkeypatch):
    (tmp_path / "web").mkdir()
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def client(monkeypatch) -> TestClient:
    monkeypatch.setattr("api.app.own_hosts", lambda: {"192.168.1.20", "hub.local", "localhost"})
    monkeypatch.delenv(ALLOWED_HOSTS_ENV, raising=False)
    return TestClient(app_generator())


@pytest.mark.parametrize("origin", [
    ORIGIN_ON_HUB, "http://192.168.1.20:3000", "https://192.168.1.20:8443", "http://192.168.1.20",
    "http://hub.local:8080", "http://HUB.local:8080", "http://localhost:5173",
])
def test_origins_on_the_hubs_own_hosts_are_allowed_on_any_port(client, origin):
    response = client.get("/info", headers={"Origin": origin})

    assert response.headers["access-control-allow-origin"] == origin


@pytest.mark.parametrize("origin", [
    "http://192.168.1.21:8080", "https://evil.example", "http://192.168.1.20.evil.example:8080",
    "http://evil.example/192.168.1.20", "http://192.168.1.20:8080.evil.example", "null",
])
def test_other_origins_are_not_allowed(client, origin):
    assert "access-control-allow-origin" not in client.get("/info", headers={"Origin": origin}).headers


def test_configured_hosts_are_allowed_too(monkeypatch):
    monkeypatch.setattr("api.app.own_hosts", lambda: {"192.168.1.20"})
    monkeypatch.setenv(ALLOWED_HOSTS_ENV, "my-laptop.local, 10.0.0.5")
    client = TestClient(app_generator())

    allowed = client.get("/info", headers={"Origin": "http://my-laptop.local:5173"})
    other = client.get("/info", headers={"Origin": "http://10.0.0.5:8080"})
    denied = client.get("/info", headers={"Origin": "http://elsewhere:8080"})

    assert allowed.headers["access-control-allow-origin"] == "http://my-laptop.local:5173"
    assert other.headers["access-control-allow-origin"] == "http://10.0.0.5:8080"
    assert "access-control-allow-origin" not in denied.headers


def test_preflight_requests_are_only_answered_for_allowed_origins(client):
    def preflight(origin):
        return client.options("/devices/1/layout", headers={
            "Origin": origin,
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "content-type",
        })

    allowed = preflight(ORIGIN_ON_HUB)
    denied = preflight("http://evil.example")

    assert allowed.status_code == 200
    assert "PUT" in allowed.headers["access-control-allow-methods"]
    assert "access-control-allow-origin" not in denied.headers


def test_configured_hosts_are_parsed_from_the_environment(monkeypatch):
    monkeypatch.delenv(ALLOWED_HOSTS_ENV, raising=False)
    assert configured_hosts() == set()

    monkeypatch.setenv(ALLOWED_HOSTS_ENV, " localhost ,, Hub.Local ")
    assert configured_hosts() == {"localhost", "hub.local"}


def test_own_hosts_include_loopback_and_the_hostname(monkeypatch):
    monkeypatch.setattr("api.cors.socket.gethostname", lambda: "Pi-Hub.local")

    hosts = own_hosts()

    assert {"localhost", "127.0.0.1", "[::1]", "pi-hub.local", "pi-hub"} <= hosts


def test_regex_escapes_hosts():
    pattern = re.compile(allowed_origin_regex(["a.b"]))

    assert pattern.fullmatch("http://a.b:80")
    assert not pattern.fullmatch("http://aXb:80")
