from core.coach_text import coach_corner
from core.sections import Corner


def _m(**k):
    base = dict(brake_m=100, entry_kmh=50, min_kmh=30, apex_m=120, accel_m=125, exit_kmh=45)
    base.update(k)
    return base


def test_early_braking_advice():
    c = Corner(number=1, start_m=90, apex_m=120, end_m=150)
    out = coach_corner(c, _m(), _m(brake_m=92), 0.12, 0.02, None)
    assert "8 m antes" in out["entrada"] and "frenagem para frente" in out["acao"]


def test_slow_exit_advice():
    c = Corner(number=1, start_m=90, apex_m=120, end_m=150)
    out = coach_corner(c, _m(), _m(accel_m=133, exit_kmh=41), 0.0, 0.2, None)
    assert "mais tarde" in out["saida"] and "<b>" in out["saida"] and "saída" in out["acao"]


def test_better_pass():
    c = Corner(number=1, start_m=90, apex_m=120, end_m=150)
    out = coach_corner(c, _m(), _m(), -0.05, -0.05, None)
    assert "melhor" in out["acao"]
