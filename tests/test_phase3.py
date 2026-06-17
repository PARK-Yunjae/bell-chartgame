"""Phase 3 통과기준 검증.

- system_signal이 사용자 신호 정의(지지선/20일선/수급)대로 BUY/WAIT/SKIP을 낸다
- score_decision이 시스템 신호와 대조 채점 + 복기 근거를 제공한다

신호 규칙은 합성 시나리오로 결정적으로 검증한다(무작위 종목 의존 없음).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.scenario import Scenario       # noqa: E402
from core import decision                 # noqa: E402


def fake_scenario(low, close, ma20, foreign, inst, support_prev_low=94):
    """앵커(마지막 봉)의 신호 요소를 직접 지정한 합성 시나리오."""
    base = dict(open=100, high=105, low=low, close=close, volume=10_000,
                ma20=ma20, support_prev_low=support_prev_low,
                foreign_net=0, inst_net=0)
    rows = [dict(base) for _ in range(3)]
    rows[-1]["foreign_net"] = foreign   # 3일 합 = 마지막 값(앞 2일 0)
    rows[-1]["inst_net"] = inst
    hist = pd.DataFrame(rows)
    fut = pd.DataFrame([dict(open=close, high=close + 1, low=close - 1, close=close + 1)] * 5)
    return Scenario("000000", "테스트", "daily", pd.Timestamp("2020-01-01"), hist, fut, None, {})


def test_skip_on_support_break():
    s = fake_scenario(low=90, close=110, ma20=100, foreign=100, inst=100)  # low<94 이탈
    assert decision.system_signal(s)["signal"] == "SKIP"


def test_skip_on_both_selling():
    s = fake_scenario(low=96, close=110, ma20=100, foreign=-100, inst=-100)  # 양주체 순매도
    assert decision.system_signal(s)["signal"] == "SKIP"


def test_buy_on_all_conditions():
    s = fake_scenario(low=96, close=110, ma20=100, foreign=100, inst=0)  # 지지유지+20MA위+외인유입
    assert decision.system_signal(s)["signal"] == "BUY"


def test_wait_when_below_ma20():
    s = fake_scenario(low=96, close=90, ma20=100, foreign=100, inst=0)  # 지지유지나 20MA 하회
    assert decision.system_signal(s)["signal"] == "WAIT"


def test_score_matches_system_and_has_review():
    s = fake_scenario(low=96, close=110, ma20=100, foreign=100, inst=0)  # 시스템=BUY
    good = decision.score_decision(s, "BUY")
    bad = decision.score_decision(s, "SKIP")
    assert good["match"] and good["points"] > 0
    assert not bad["match"] and bad["points"] < 0
    assert len(good["reasons"]) >= 3 and "result_note" in good     # 복기 설명 존재


def test_signal_consistency_score_on_real_scenario():
    """실데이터 시나리오에서도 시스템 신호와 동일 선택은 항상 일치 채점."""
    import core.scenario as sc
    s = sc.make_daily_scenario(seed=31)
    sig = decision.system_signal(s)["signal"]
    assert decision.score_decision(s, sig)["match"] is True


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
