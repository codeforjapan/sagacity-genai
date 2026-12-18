from fastapi.testclient import TestClient

from app import main


def client(monkeypatch, answer="市がお金を出します。"):
    async def fake_llm(messages):
        return answer

    monkeypatch.setattr(main, "llm_call", fake_llm)
    monkeypatch.setattr(main, "API_KEY", "k")
    monkeypatch.setattr(main.intauth, "SECRET", "")
    return TestClient(main.app)


def test_health(monkeypatch):
    assert client(monkeypatch).get("/health").json() == {"status": "ok"}


def test_invoke_requires_api_key(monkeypatch):
    res = client(monkeypatch).post("/invoke", json={"inputs": {"text": "a"}})
    assert res.status_code == 401


def test_invoke_requires_user(monkeypatch):
    res = client(monkeypatch).post(
        "/invoke", json={"inputs": {"text": "a"}}, headers={"x-api-key": "k"}
    )
    assert res.status_code == 401


def test_invoke_returns_markdown(monkeypatch):
    res = client(monkeypatch).post(
        "/invoke",
        json={"inputs": {"text": "市が支援します。", "furigana": "paren", "wakachi": "yes"}},
        headers={"x-api-key": "k", "x-user-id": "u1"},
    )
    assert res.status_code == 200
    out = res.json()["outputs"]
    assert "## やさしい日本語" in out
    assert "市がお金を出します。" in out
    assert "## ふりがな" in out
    assert "## 分かち書き" in out
    assert "## チェック" in out


def test_invoke_empty_input_is_400(monkeypatch):
    res = client(monkeypatch).post(
        "/invoke", json={"inputs": {}}, headers={"x-api-key": "k", "x-user-id": "u1"}
    )
    assert res.status_code == 400
