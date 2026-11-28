def test_check_rejects_wrong_key(monkeypatch):
    monkeypatch.setenv("AUTH_API_KEY", "k" * 8)
    from src.engine import check
    assert check("x" * 8) is False
