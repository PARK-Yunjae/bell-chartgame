"""채점 (UI 비의존).

Tier 2(미래시): 다음 거래일/구간의 방향 예측을 채점하고,
'진입 직전에 어떤 신호가 있었는가'를 짚어주는 학습 피드백을 만든다.
"""
from __future__ import annotations

import pandas as pd

from .scenario import Scenario

POINTS_CORRECT = 10
POINTS_WRONG = -5


def _last_signals(scn: Scenario) -> list[str]:
    """진입 직전(T) 상태 요약 — 복기용."""
    h = scn.history
    last = h.iloc[-1]
    notes: list[str] = []
    if "ma20" in h.columns and not pd.isna(last["ma20"]):
        notes.append("20일선 " + ("위" if last["close"] >= last["ma20"] else "아래"))
    if "support_prev_low" in h.columns and not pd.isna(last["support_prev_low"]):
        notes.append("지지선 " + ("유지" if last["low"] >= last["support_prev_low"] else "이탈"))
    if "foreign_net" in h.columns:
        f3 = h["foreign_net"].tail(3).sum()
        notes.append("외인 3일 " + ("순매수" if f3 > 0 else "순매도"))
    if "inst_net" in h.columns:
        i3 = h["inst_net"].tail(3).sum()
        notes.append("기관 3일 " + ("순매수" if i3 > 0 else "순매도"))
    return notes


def score_direction(scn: Scenario, guess: str, target: str = "next") -> dict:
    """guess in {'up','down'}, target in {'next','horizon'}."""
    oc = scn.outcome()
    if target == "next":
        actual_dir, actual_pct = oc["next_direction"], oc["next_return_pct"]
    else:
        hp = oc["horizon_return_pct"]
        actual_dir = "up" if hp > 0 else ("down" if hp < 0 else "flat")
        actual_pct = hp

    push = actual_dir == "flat"           # 보합 = 무승부
    correct = (guess == actual_dir) and not push
    points = 0 if push else (POINTS_CORRECT if correct else POINTS_WRONG)

    verdict = "무승부" if push else ("정답 ✅" if correct else "오답 ❌")
    sign = "+" if actual_pct > 0 else ""
    label = "다음날" if target == "next" else "구간"
    feedback = f"{verdict} · {label} {sign}{actual_pct}%  ·  진입 직전: " + ", ".join(_last_signals(scn))

    return {
        "guess": guess,
        "target": target,
        "actual_direction": actual_dir,
        "actual_pct": actual_pct,
        "correct": correct,
        "push": push,
        "points": points,
        "feedback": feedback,
    }
