"""차트 미래시 게임 — 일봉(방향/의사결정) · 분봉(당일/오버나잇).

데이터 소스: data_bundle 가 있으면 그걸 쓰고(배포용), 없으면 원천에서 즉석 생성(로컬).

실행: ..\\_venvs\\closingbell-py312\\Scripts\\streamlit.exe run ui_streamlit/app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import scenario as sc          # noqa: E402
from core import scoring                  # noqa: E402
from core import decision                 # noqa: E402
from core import bundle                   # noqa: E402
from core import tags                     # noqa: E402
from ui_streamlit.chart import build_play_figure  # noqa: E402

st.set_page_config(page_title="차트 미래시", page_icon="📈", layout="wide")

# 라벨 -> (데이터모드, 게임, 미래모드, 채점타깃)
MODES = {
    "일봉 · 방향 예측": ("daily", "dir", None, "next"),
    "일봉 · 의사결정 (BUY/WAIT/SKIP)": ("daily", "decision", None, None),
    "분봉 · 당일 (점심→종가)": ("minute", "dir", "intraday", "horizon"),
    "분봉 · 오버나잇 (점심→다음날)": ("minute", "dir", "overnight", "horizon"),
}
DENSITY = {
    "순수 차트 (캔들+이평선)": (False, False),
    "수급 포함 (+외인/기관)": (True, False),
    "풀 정보 (+공매도)": (True, True),
}


def fresh_scenario(data_mode, future_mode, price_bucket, pattern):
    if bundle.available():
        return bundle.sample(mode=data_mode, future_mode=future_mode,
                             price_bucket=price_bucket, pattern=pattern)
    # 로컬 폴백 (번들 없을 때)
    if data_mode == "minute":
        return sc.make_minute_scenario(future_mode=future_mode)
    return sc.make_daily_scenario(lookback=250, horizon=5)


def new_round():
    o = st.session_state.opts
    st.session_state.scn = fresh_scenario(o["data_mode"], o["future_mode"], o["price"], o["pattern"])
    st.session_state.phase = "guess"
    st.session_state.result = None


def _record(res):
    s = st.session_state.score
    s["plays"] += 1
    s["points"] += res["points"]
    if res.get("correct") or res.get("match"):
        s["correct"] += 1
    # 방향게임 base rate 추적 (실력 = 적중률 vs '다수방향 찍기', 점수 아님)
    if res.get("kind") == "dir" and not res.get("push"):
        s["dir_plays"] = s.get("dir_plays", 0) + 1
        s["dir_correct"] = s.get("dir_correct", 0) + int(bool(res.get("correct")))
        if res.get("actual_direction") == "up":
            s["dir_up"] = s.get("dir_up", 0) + 1
    try:                              # 찍기 기록 영속화(세션 넘어 실력 측정) — 실패해도 게임 무중단
        from core import playlog
        playlog.append_play(st.session_state.scn, res, res.get("kind", "decision"))
    except Exception:
        pass
    st.session_state.result = res
    st.session_state.phase = "reveal"


def do_guess(direction, target):
    res = scoring.score_direction(st.session_state.scn, direction, target=target)
    res["kind"] = "dir"
    _record(res)
    st.rerun()


def do_decision(pick):
    res = decision.score_decision(st.session_state.scn, pick)
    d = st.session_state.t3stats.setdefault(res["system_signal"], {"plays": 0, "match": 0})
    d["plays"] += 1
    d["match"] += int(res["match"])
    _record(res)
    st.rerun()


def recent_supply_table(scn, show_short):
    import pandas as pd
    h = scn.history.tail(5).reset_index(drop=True)
    n = len(h)

    def fmt(v):
        return "-" if pd.isna(v) else f"{int(v):,}"   # 천단위 콤마, 단위=주(1주)

    labels = [("기준일" if (n - 1 - i) == 0 else f"{n - 1 - i}일 전") for i in range(n)]
    data = {"시점": labels,
            "외인 순매수(주)": [fmt(v) for v in h["foreign_net"]],
            "기관 순매수(주)": [fmt(v) for v in h["inst_net"]]}
    if show_short and "short_ratio" in h.columns:
        data["공매도 비중(%)"] = [("-" if pd.isna(v) else f"{v:.2f}") for v in h["short_ratio"]]
    return pd.DataFrame(data).set_index("시점")


# ---- 사이드바 --------------------------------------------------------------
with st.sidebar:
    st.header("🎮 모드")
    mode_label = st.radio("무엇을 연습할까요?", list(MODES), index=0)
    data_mode, game, future_mode, target = MODES[mode_label]

    st.divider()
    st.header("🎲 시나리오 다양성")
    price = st.selectbox("주가대", ["전체"] + tags.PRICE_BUCKETS, index=0)
    pattern = st.selectbox("차트 패턴", ["전체"] + tags.PATTERNS, index=0)

    st.divider()
    st.header("⚙️ 표시 설정")
    if data_mode == "daily":
        show_supply, show_short = DENSITY[st.radio("정보 밀도", list(DENSITY), index=0)]
    else:
        show_supply, show_short = False, False
        st.caption("분봉 모드: 5분봉 캔들 + 5분봉 20MA")
    mas = st.multiselect("이동평균선", [5, 20, 60, 120, 240],
                         default=[5, 20] if data_mode == "minute" else [5, 20, 60, 120, 240])
    if data_mode == "daily":
        window = st.select_slider("표시 기간(봉)", options=[60, 120, 250], value=120)
    else:
        window = None  # 분봉은 당일 전체 표시
    if not bundle.available():
        st.warning("data_bundle 없음 → 로컬 원천에서 즉석 생성 중", icon="⚠️")

# ---- 초기화 / 옵션 변경 시 새 라운드 ---------------------------------------
opts = {"data_mode": data_mode, "future_mode": future_mode, "price": price, "pattern": pattern}
if "score" not in st.session_state:
    st.session_state.score = {"plays": 0, "correct": 0, "points": 0}
    st.session_state.t3stats = {}
sig = (mode_label, price, pattern)
if st.session_state.get("sig") != sig:
    st.session_state.sig = sig
    st.session_state.opts = opts
    new_round()

scn = st.session_state.scn
reveal = st.session_state.phase == "reveal"
score = st.session_state.score

# ---- 헤더 ------------------------------------------------------------------
st.title("📈 차트 미래시")
acc = f"{score['correct'] / score['plays'] * 100:.0f}%" if score["plays"] else "-"
c = st.columns(3)
c[0].metric("플레이", score["plays"])
c[1].metric("적중", f"{score['correct']}/{score['plays']}  ({acc})")
c[2].metric("점수", score["points"])
# 실력 = '적중률 vs 다수방향(base rate)' 엣지. 점수는 게임용(코인플립도 누적 +라 착시).
_dp = score.get("dir_plays", 0)
if _dp >= 10:
    _base = max(score.get("dir_up", 0), _dp - score.get("dir_up", 0)) / _dp * 100
    _edge = score["dir_correct"] / _dp * 100 - _base
    st.caption(
        f"🎯 방향 적중률 **{score['dir_correct'] / _dp * 100:.0f}%** vs 다수방향(base) {_base:.0f}% "
        f"→ 엣지 **{_edge:+.0f}%p** (N={_dp}) · *점수 아닌 이 엣지가 실력. ⚠️생존편향(상폐 제외)으로 실제론 더 낮음*"
    )

# ---- 차트 ------------------------------------------------------------------
st.plotly_chart(
    build_play_figure(scn, reveal=reveal, mas=tuple(mas),
                      show_supply=show_supply, show_short=show_short, window=window),
    use_container_width=True,
)
if show_supply and "foreign_net" in scn.history.columns and scn.history["foreign_net"].notna().any():
    st.caption("최근 5거래일 수급 · 단위 주(1주), 양수=순매수 · '기준일'=예측 직전 마지막 봉")
    st.dataframe(recent_supply_table(scn, show_short), use_container_width=True)

# ---- 입력 ------------------------------------------------------------------
if not reveal:
    if game == "dir":
        q = {"next": "다음 거래일 종가는?",
             "intraday": "장 마감 시 가격은 지금보다?",
             "overnight": "다음날 점심까지, 지금보다?"}
        st.subheader(q["next"] if data_mode == "daily" else q[future_mode])
        b = st.columns(2)
        if b[0].button("📈 상승/오를 것", use_container_width=True):
            do_guess("up", target)
        if b[1].button("📉 하락/내릴 것", use_container_width=True):
            do_guess("down", target)
    else:
        st.subheader("지금 이 종목, 당신의 판단은?")
        b = st.columns(3)
        if b[0].button("🟢 BUY", use_container_width=True):
            do_decision("BUY")
        if b[1].button("🟡 WAIT", use_container_width=True):
            do_decision("WAIT")
        if b[2].button("🔴 SKIP", use_container_width=True):
            do_decision("SKIP")

# ---- 공개 / 복기 -----------------------------------------------------------
else:
    r = st.session_state.result
    oc = scn.outcome()
    if r["kind"] == "dir":
        (st.success if r["correct"] else st.info if r["push"] else st.error)(r["feedback"])
    else:
        (st.success if r["match"] else st.error)(f"내 판단 **{r['pick']}** · {r['verdict']}")
        with st.container(border=True):
            st.markdown("**🔎 복기 — 진입 직전(T) 신호**")
            for rsn in r["reasons"]:
                st.write("· " + rsn)
            st.info(r["result_note"])

    if data_mode == "daily":
        m = st.columns(4)
        m[0].metric("다음날", f"{oc['next_return_pct']:+.2f}%")
        m[1].metric("5일 후", f"{oc['horizon_return_pct']:+.2f}%")
        m[2].metric("구간 고점", f"{oc['horizon_max_pct']:+.2f}%")
        m[3].metric("종목", scn.name, help=f"{scn.code} · 기준일 {scn.anchor.date()}")
    else:
        m = st.columns(4)
        m[0].metric("보유 종료까지", f"{oc['horizon_return_pct']:+.2f}%")
        m[1].metric("구간 고점", f"{oc['horizon_max_pct']:+.2f}%")
        m[2].metric("구간 저점", f"{oc['horizon_min_pct']:+.2f}%")
        m[3].metric("종목", scn.name, help=f"{scn.code} · 컷오프 {scn.anchor}")

    if game == "decision" and st.session_state.t3stats:
        with st.expander("📊 의사결정 약점 리포트 (시스템 신호별 일치율)"):
            for s_ in decision.SIGNALS:
                d = st.session_state.t3stats.get(s_)
                if d and d["plays"]:
                    st.write(f"· **{s_}**: {d['match']}/{d['plays']} 일치 ({d['match'] / d['plays'] * 100:.0f}%)")

    if st.button("다음 종목 ▶", type="primary", use_container_width=True):
        new_round()
        st.rerun()
