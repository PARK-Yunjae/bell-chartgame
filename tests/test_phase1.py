"""Phase 1 통과기준 검증.

- 수급 단위/부호 실데이터 가정이 유지되는가
- 시나리오의 표시창/은닉미래/수급이 정확히 추출되는가 (미래 누수 없음)
- 시드 재현성, 식별정보 은닉

pytest 또는 단독 실행(python test_phase1.py) 모두 가능.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import data_access as da   # noqa: E402
from core import scenario as sc       # noqa: E402

LIQUID = "005930"  # 삼성전자 — 수급 의미 검증용 기준 종목
LOOKBACK, HORIZON = 120, 5


# ---------------------------------------------------------------- 데이터 의미
def test_supply_units_are_shares():
    """외인+기관+개인 순매수가 ~0으로 상쇄 => 단위는 주(shares)."""
    df = da.daily_with_supply(LIQUID).dropna(subset=["foreign_net", "inst_net", "indiv_net"])
    assert len(df) > 500
    residual = (df["foreign_net"] + df["inst_net"] + df["indiv_net"]).abs().median()
    assert residual < 0.10 * df["volume"].median(), f"잔차가 큼: {residual}"


def test_foreign_sign_matches_direction():
    """외인 순매수(+)는 상승과 양의 상관 => 부호 의미 확정."""
    df = da.daily_with_supply(LIQUID).copy()
    df["chg_pct"] = df["close"].pct_change() * 100
    df = df.dropna(subset=["foreign_net", "chg_pct"])
    assert df["foreign_net"].corr(df["chg_pct"]) > 0.1


def test_flu_rt_is_pct_times_100():
    df = da.daily_with_supply(LIQUID).copy()
    df["chg_pct"] = df["close"].pct_change() * 100
    m = df.dropna(subset=["flu_rt", "chg_pct"])
    m = m[(m["chg_pct"].abs() > 0.5)]
    ratio = (m["flu_rt"] / m["chg_pct"]).median()
    assert 95 < ratio < 105, f"flu_rt/chg_pct={ratio}"


def test_stock_name_decodes_korean():
    """cp949 디코딩 확인 — 깨지면 ASCII만 남는다."""
    name = da.stock_name(LIQUID)
    assert name == "삼성전자", f"got {name!r}"


# ---------------------------------------------------------------- 시나리오
def _scn(seed):
    return sc.make_daily_scenario(seed=seed, lookback=LOOKBACK, horizon=HORIZON)


def test_scenario_shapes():
    s = _scn(1)
    assert len(s.history) == LOOKBACK
    assert len(s.future) == HORIZON
    for col in ("foreign_net", "inst_net", "indiv_net", "ma20", "support_prev_low"):
        assert col in s.history.columns


def test_no_future_leak():
    """보이는 구간의 마지막 날짜 == anchor, 미래는 모두 그 이후."""
    s = _scn(2)
    assert s.history["date"].max() == s.anchor
    assert s.future["date"].min() > s.anchor
    assert s.history["date"].is_monotonic_increasing
    assert s.future["date"].is_monotonic_increasing


def test_reproducible_by_seed():
    a, b = _scn(42), _scn(42)
    assert a.code == b.code and a.anchor == b.anchor


def test_public_history_hides_identity():
    s = _scn(3)
    pub = s.public_history()
    assert "date" not in pub.columns and "code" not in pub.columns
    assert pub.index.name == "t"
    assert len(pub) == LOOKBACK


def test_outcome_matches_manual():
    s = _scn(4)
    base = s.history["close"].iloc[-1]
    nxt = s.future["close"].iloc[0]
    expect = round((nxt / base - 1) * 100, 2)
    assert s.outcome()["next_return_pct"] == expect


def test_liquidity_filter():
    """구간 거래대금이 하한 이상."""
    s = _scn(5)
    turnover = (s.history["close"] * s.history["volume"]).median()
    assert turnover >= 5e8


# ---------------------------------------------------------------- 단독 실행
if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"PASS  {fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL  {fn.__name__}: {e}")
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    sys.exit(1 if failed else 0)
