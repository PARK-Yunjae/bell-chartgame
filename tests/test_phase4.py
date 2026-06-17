"""Phase 4 (분봉 모드) 검증.

- 5분봉 시나리오의 표시창/미래가 점심 진입 워크플로대로 잘렸는가
- 당일 잔여 / 오버나잇(다음날 점심) 두 모드가 올바른가
- 미래 누수 없음, 5분봉 20MA 존재
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import scenario as sc       # noqa: E402

LUNCH_FROM = pd.to_datetime("11:00").time()
LUNCH_TO = pd.to_datetime("13:00").time()


def test_intraday_shapes_and_ma():
    s = sc.make_minute_scenario(seed=1, future_mode="intraday")
    assert s.mode == "minute"
    assert len(s.history) >= 20 and "ma20" in s.history.columns
    assert s.history["ma20"].iloc[-1] == s.history["ma20"].iloc[-1]  # not NaN
    assert len(s.future) >= 1


def test_anchor_in_lunch_window():
    s = sc.make_minute_scenario(seed=2, future_mode="intraday")
    t = s.anchor.time()
    assert LUNCH_FROM <= t <= LUNCH_TO


def test_intraday_future_same_day_after_cutoff():
    s = sc.make_minute_scenario(seed=3, future_mode="intraday")
    assert (s.future["date"] == s.history["date"].iloc[-1]).all()
    assert s.future["dt"].min() > s.anchor


def test_overnight_future_is_next_trading_day():
    s = sc.make_minute_scenario(seed=4, future_mode="overnight")
    assert s.future["date"].iloc[0] > s.history["date"].iloc[-1]
    assert (s.future["dt"].dt.time <= LUNCH_TO).all()


def test_no_future_leak():
    s = sc.make_minute_scenario(seed=5, future_mode="overnight")
    assert s.history["dt"].max() == s.anchor
    assert s.future["dt"].min() > s.anchor
    oc = s.outcome()
    assert "horizon_return_pct" in oc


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
