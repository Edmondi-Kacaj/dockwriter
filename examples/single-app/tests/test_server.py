from hello.server import greeting


def test_greeting(monkeypatch):
    monkeypatch.setenv("GREETING", "hi")
    assert greeting("you") == "hi, you!"
