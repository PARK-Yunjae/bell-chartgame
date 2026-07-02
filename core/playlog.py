"""찍기 기록 영속화 — 세션을 넘어 '재량 적중률'을 측정하기 위한 로그.

게임은 세션 메모리로만 점수를 집계하므로 끄면 사라진다. 이 모듈은 매 찍기를
play_log.csv(프로젝트 루트, git 무시)에 append → 100~200판 누적 후 셋업별
적중률 vs base rate 분석 가능(백테스트가 못 잡는 사용자 재량 엣지 측정).
게임 흐름을 절대 막지 않도록 모든 예외를 삼킨다.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

LOG = Path(__file__).resolve().parents[1] / "play_log.csv"


def append_play(scn, res: dict, game: str) -> None:
    try:
        oc = scn.outcome()
        if scn.mode == "daily":
            actual_dir = oc["next_direction"]
        else:
            hp = oc["horizon_return_pct"]
            actual_dir = "up" if hp > 0 else ("down" if hp < 0 else "flat")
        row = {
            "ts": datetime.now().isoformat(timespec="seconds"),
            "mode": scn.mode,
            "future_mode": scn.params.get("future_mode", "daily"),
            "game": game,
            "code": scn.code,
            "name": scn.name,
            "anchor": str(scn.anchor),
            "guess": res.get("guess") or res.get("pick"),
            "actual_direction": actual_dir,
            "next_pct": oc.get("next_return_pct"),
            "horizon_pct": oc.get("horizon_return_pct"),
            "correct": res.get("correct"),
            "match": res.get("match"),
            "points": res.get("points"),
        }
        pd.DataFrame([row]).to_csv(
            LOG, mode="a", header=not LOG.exists(), index=False, encoding="utf-8-sig"
        )
    except Exception:
        pass  # 로깅 실패가 게임을 막지 않게
