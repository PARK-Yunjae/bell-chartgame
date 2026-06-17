"""Phase 2 통과기준 검증 (헤드리스).

브라우저 없이 '한 판'의 게임 로직(시나리오→예측→채점)과 차트 figure 빌드를 검증한다.
앱 부팅 확인은 별도(streamlit run).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import scenario as sc       # noqa: E402
from core import scoring               # noqa: E402
from ui_streamlit.chart import build_play_figure  # noqa: E402


def test_one_full_round_produces_score():
    s = sc.make_daily_scenario(seed=11, horizon=5)
    res = scoring.score_direction(s, "up", target="next")
    assert {"correct", "points", "actual_direction", "feedback"} <= set(res)
    assert isinstance(res["correct"], bool)
    assert res["actual_direction"] in ("up", "down", "flat")
    assert isinstance(res["points"], int)


def test_correct_guess_scores_positive():
    s = sc.make_daily_scenario(seed=12)
    oc = s.outcome()
    if oc["next_direction"] == "flat":
        return  # 보합은 검증 제외
    good = scoring.score_direction(s, oc["next_direction"])
    bad_dir = "up" if oc["next_direction"] == "down" else "down"
    bad = scoring.score_direction(s, bad_dir)
    assert good["correct"] and good["points"] > 0
    assert not bad["correct"] and bad["points"] < 0


def test_figure_hides_future_until_reveal():
    s = sc.make_daily_scenario(seed=13)
    f0 = build_play_figure(s, reveal=False)
    f1 = build_play_figure(s, reveal=True)
    cs0 = next(t for t in f0.data if t.type == "candlestick")
    cs1 = next(t for t in f1.data if t.type == "candlestick")
    assert len(cs0.close) == len(s.history)                       # 공개 전: 미래 없음
    assert len(cs1.close) == len(s.history) + len(s.future)       # 공개 후: 미래 포함


def test_feedback_has_signal_notes():
    s = sc.make_daily_scenario(seed=14)
    fb = scoring.score_direction(s, "up")["feedback"]
    assert isinstance(fb, str) and "진입 직전" in fb


def test_long_term_mas_are_full():
    """MA120/240이 표시구간 전체에서 부분평균이 아닌 온전한 값 (워밍업 확인)."""
    s = sc.make_daily_scenario(seed=21)
    for col in ("ma120", "ma240"):
        assert col in s.history.columns
        assert s.history[col].notna().all(), f"{col}에 NaN/부분평균 존재"


def test_supply_is_active():
    """require_supply=True면 외인 또는 기관이 의미있게 들어온 구간만 선택된다."""
    s = sc.make_daily_scenario(seed=22)
    active = max(s.history["foreign_net"].abs().median(),
                 s.history["inst_net"].abs().median())
    assert active >= 1000


def test_window_limits_display():
    """window로 표시 봉 수가 제한된다 (과거는 더 들고 있어도 끝 N개만)."""
    s = sc.make_daily_scenario(seed=24, lookback=250)
    f = build_play_figure(s, reveal=False, window=60)
    cs = next(t for t in f.data if t.type == "candlestick")
    assert len(cs.close) == 60
    fr = build_play_figure(s, reveal=True, window=60)
    csr = next(t for t in fr.data if t.type == "candlestick")
    assert len(csr.close) == 60 + len(s.future)


def test_panels_scale_with_density():
    s = sc.make_daily_scenario(seed=23)
    names = lambda fig: {t.name for t in fig.data}
    pure = names(build_play_figure(s, show_supply=False, show_short=False))
    full = names(build_play_figure(s, show_supply=True, show_short=True))
    assert "외인" not in pure and "공매도비중" not in pure   # 순수 차트: 수급/공매도 없음
    assert "외인" in full and "기관" in full                  # 풀 정보: 수급 패널 존재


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
