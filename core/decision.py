"""Tier 3 의사결정 — BUY/WAIT/SKIP (UI 비의존).

ClosingBell 신호 정의(일봉 적응판):
  BUY  : 지지선(전일 저가) 유지 + 종가 20일선 위(회복 안착) + 외인/기관 순매수 유입
  WAIT : 지지선은 지키나 20일선 하회 중 또는 수급 주체 혼조세
  SKIP : 전일 저가(지지선) 이탈, 또는 외인·기관 동시 순매도

원 정의의 '5분봉 20MA 회복'·'리스크 공시'는 분봉/공시 데이터가 필요하므로
일봉 모드에서는 '일봉 20일선'·'수급'으로 대체한다. (분봉판은 Phase 4)
"""
from __future__ import annotations

import pandas as pd

from .scenario import Scenario

SIGNALS = ("BUY", "WAIT", "SKIP")
POINTS_MATCH, POINTS_MISS = 10, -5


def system_signal(scn: Scenario) -> dict:
    """앵커(T) 시점의 신호와 판단 근거를 반환."""
    h = scn.history
    last = h.iloc[-1]

    support = last.get("support_prev_low")
    support_held = bool(pd.notna(support) and last["low"] >= support)

    ma20 = last.get("ma20")
    above_ma20 = bool(pd.notna(ma20) and last["close"] >= ma20)

    f3 = float(h["foreign_net"].tail(3).sum()) if "foreign_net" in h.columns else 0.0
    i3 = float(h["inst_net"].tail(3).sum()) if "inst_net" in h.columns else 0.0
    foreign_in, inst_in = f3 > 0, i3 > 0
    both_selling = f3 < 0 and i3 < 0

    if not support_held:
        signal = "SKIP"
    elif both_selling:
        signal = "SKIP"
    elif above_ma20 and (foreign_in or inst_in):
        signal = "BUY"
    else:
        signal = "WAIT"

    reasons = [
        "지지선(전일 저가) " + ("유지 ✅" if support_held else "이탈 ❌"),
        "종가 20일선 " + ("위 ✅" if above_ma20 else "아래 ❌"),
        "외인 3일 " + ("순매수 ✅" if foreign_in else "순매도/중립 ❌"),
        "기관 3일 " + ("순매수 ✅" if inst_in else "순매도/중립 ❌"),
    ]
    return {
        "signal": signal,
        "reasons": reasons,
        "factors": {
            "support_held": support_held, "above_ma20": above_ma20,
            "foreign_in": foreign_in, "inst_in": inst_in, "both_selling": both_selling,
        },
    }


def score_decision(scn: Scenario, pick: str) -> dict:
    """플레이어 판단을 시스템 신호와 대조 채점 + 결과(참고) + 복기."""
    sig = system_signal(scn)
    match = pick == sig["signal"]
    oc = scn.outcome()
    nxt = oc["next_return_pct"]

    if pick == "BUY":
        ok = nxt > 0
        result_note = f"BUY → 다음날 {nxt:+.2f}%  " + ("· 수익 ✅" if ok else "· 손실 ❌")
    elif pick == "SKIP":
        ok = nxt <= 0
        result_note = f"SKIP → 다음날 {nxt:+.2f}%  " + ("· 하락 회피 ✅" if ok else "· 상승 놓침 ❌")
    else:  # WAIT
        result_note = f"WAIT → 다음날 {nxt:+.2f}%  · 관망"

    verdict = "시스템과 일치 ✅" if match else f"시스템 신호는 {sig['signal']} 였음 ❌"
    return {
        "kind": "decision",
        "pick": pick,
        "system_signal": sig["signal"],
        "match": match,
        "points": POINTS_MATCH if match else POINTS_MISS,
        "reasons": sig["reasons"],
        "result_note": result_note,
        "outcome": oc,
        "verdict": verdict,
    }
