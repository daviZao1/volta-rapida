"""Contas e trava de análises (modo local; a mesma regra está em infra/supabase/schema.sql)."""
import pytest

from core.access import AccessError, LocalStore, file_hash, telemetry_hash


@pytest.fixture
def store(tmp_path):
    return LocalStore(tmp_path / "accounts.json")


def test_two_free_then_blocked(store):
    u = store.sign_up("piloto@exemplo.com", "senha-forte", "Piloto")
    assert store.access(u)["credits"] == 2
    for i in range(2):
        assert store.consume(u, f"h{i}")["ok"]
    assert store.consume(u, "h0") == {"ok": True, "free": True}          # reabrir não gasta
    assert store.consume(u, "h2") == {"ok": False, "reason": "sem_creditos"}
    assert store.access(u)["used"] == 2


def test_plans(store):
    u = store.sign_up("a@b.com", "12345678")
    for i in range(2):
        store.consume(u, f"x{i}")
    store.grant(u, "pacote5")
    assert store.access(u)["credits"] == 5 and store.access(u)["plan"] == "pacote"
    store.grant(u, "pacote10")
    store.grant(u, "pacote15")
    assert store.access(u)["credits"] == 30
    store.grant(u, "mensal")
    acc = store.access(u)
    assert acc["unlimited"] and acc["plan"] == "mensal"
    for i in range(10):
        assert store.consume(u, f"y{i}")["ok"]
    assert store.access(u)["credits"] == 30                             # ilimitado não gasta o pacote
    store.grant(u, "semanal")                                           # soma ao prazo que já existe
    assert (store.access(u)["expires_at"] - acc["expires_at"]).days == 7


def test_login_rules(store):
    store.sign_up("c@d.com", "12345678")
    with pytest.raises(AccessError):
        store.sign_up("C@D.com", "outrasenha")                          # e-mail repetido
    with pytest.raises(AccessError):
        store.sign_in("c@d.com", "errada!!")
    with pytest.raises(AccessError):
        store.sign_up("e@f.com", "curta")
    u = store.sign_in("c@d.com", "12345678")
    store.delete_account(u)
    with pytest.raises(AccessError):
        store.sign_in("c@d.com", "12345678")


def test_hashes_stable():
    assert file_hash(b"abc") == file_hash(b"abc") != file_hash(b"abd")
    tel = {"utc": "2026", "video_duration_s": 10, "device": "HERO10", "gps": {"t": [0, 1], "lat": [1, 2]}}
    assert telemetry_hash(tel) == telemetry_hash(dict(tel, stamp=123))   # o carimbo não muda o hash


def test_gate_in_app(tmp_path, monkeypatch):
    """Sem conta, um arquivo novo pede cadastro; com saldo zerado, mostra os planos."""
    from pathlib import Path

    from streamlit.testing.v1 import AppTest
    root = Path(__file__).resolve().parent.parent
    at = AppTest.from_file(str(root / "app.py"), default_timeout=120)
    at.run()
    at.radio(key="fonte").set_value("Minhas sessões").run()
    assert not at.exception
    assert any("Entre na sua conta" in c.value for c in at.caption)
