from app import checks


def test_report_uses_is_up(monkeypatch):
    monkeypatch.setattr(checks, "is_up", lambda url, timeout=3.0: url.endswith("ok"))
    assert checks.report(["a/ok", "b/down"]) == {"a/ok": True, "b/down": False}
