"""tbilisi_today.d1_base(): the VPS shim after the 2026-12-16 cutover, never the frozen Cloudflare D1 when a base is
configured (every tick answered "no_candidates" for a day while it read Cloudflare)."""
import json

from tt_shorts.sources import tbilisi_today as t


def test_env_base_wins(monkeypatch, tmp_path):
    monkeypatch.setenv("TT_D1_API_BASE", "http://127.0.0.1:8790/client/v4/")
    monkeypatch.setenv("TT_PROFILE_ENV", str(tmp_path / "missing.env"))
    assert t.d1_base() == "http://127.0.0.1:8790/client/v4"


def test_profile_env_file(monkeypatch, tmp_path):
    f = tmp_path / ".env"
    f.write_text("# x\nexport TT_D1_API_BASE='http://127.0.0.1:8790/client/v4'\nOTHER=1\n", encoding="utf-8")
    monkeypatch.delenv("TT_D1_API_BASE", raising=False)
    monkeypatch.setenv("TT_PROFILE_ENV", str(f))
    assert t.d1_base() == "http://127.0.0.1:8790/client/v4"


def test_cloudflare_only_as_last_resort(monkeypatch, tmp_path):
    monkeypatch.delenv("TT_D1_API_BASE", raising=False)
    monkeypatch.setenv("TT_PROFILE_ENV", str(tmp_path / "missing.env"))
    assert t.d1_base() == t.CF_API


def test_d1_calls_the_configured_base_without_proxy(monkeypatch, tmp_path):
    seen = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, *a):
            return json.dumps({"success": True, "result": [{"results": [{"x": 1}]}]}).encode()

    class Opener:
        def __init__(self, handlers):
            seen["handlers"] = handlers

        def open(self, req, timeout=None):
            seen["url"] = req.full_url
            return Resp()

    monkeypatch.setenv("TT_D1_API_BASE", "http://127.0.0.1:8790/client/v4")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acct")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "tok")
    monkeypatch.setenv("TT_D1_DATABASE_ID", "db")
    monkeypatch.setattr(t.urllib.request, "build_opener", lambda *h: Opener(h))
    assert t.d1("SELECT 1 AS x") == [{"x": 1}]
    assert seen["url"] == "http://127.0.0.1:8790/client/v4/accounts/acct/d1/database/db/query"
    assert any(isinstance(h, t.urllib.request.ProxyHandler) for h in seen["handlers"]), "loopback skips env proxies"
