"""plotly 차트 빌더 (streamlit 비의존 — 단독 테스트 가능).

- 화이트 테마(plotly_white), 한국 관례: 상승=빨강, 하락=파랑.
- x축은 날짜 대신 위치 인덱스(0..n) — 종목/시점 식별 차단(부정행위 방지).
- window로 표시 봉 수를 조절(과거 history는 더 길게 들고 있고 끝 N개만 표시).
- 패널은 토글에 따라 동적: 가격(필수) + 거래량 + [수급] + [공매도].
- 통합 호버 + 세로 spike로 '이 캔들 = 이 수급'을 한눈에 정렬.
- reveal=True면 은닉된 미래 봉을 이어붙이고 T 경계를 표시한다.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

UP, DOWN = "#d24f45", "#3b7dd8"
# 5개 이평선 — 서로/캔들(빨강·파랑)과 구분되는 흔히 쓰는 색
MA_COLORS = {5: "#ff9800", 20: "#7b1fa2", 60: "#00897b", 120: "#3949ab", 240: "#9e9e9e"}
_HEIGHT = {"price": 0.52, "volume": 0.16, "supply": 0.18, "short": 0.14}
_TITLE = {"price": "가격", "volume": "거래량", "supply": "수급 (외인/기관 순매수, 주)", "short": "공매도 비중(%)"}


def build_play_figure(
    scenario,
    reveal: bool = False,
    mas=(5, 20, 60, 120, 240),
    show_supply: bool = True,
    show_short: bool = False,
    window: int | None = None,
) -> go.Figure:
    h = scenario.history
    if window:
        h = h.tail(window).reset_index(drop=True)
    df = pd.concat([h, scenario.future], ignore_index=True) if reveal else h.reset_index(drop=True)
    x = list(range(len(df)))

    has_supply = "foreign_net" in df.columns and df["foreign_net"].notna().any()
    panels = ["price", "volume"]
    if show_supply and has_supply:
        panels.append("supply")
    if show_short and "short_ratio" in df.columns and df["short_ratio"].notna().any():
        panels.append("short")
    heights = [_HEIGHT[p] for p in panels]
    heights = [v / sum(heights) for v in heights]
    row = {p: i + 1 for i, p in enumerate(panels)}

    fig = make_subplots(rows=len(panels), cols=1, shared_xaxes=True,
                        row_heights=heights, vertical_spacing=0.04,
                        subplot_titles=[_TITLE[p] for p in panels])

    # 가격
    fig.add_trace(go.Candlestick(
        x=x, open=df["open"], high=df["high"], low=df["low"], close=df["close"],
        name="가격", increasing_line_color=UP, decreasing_line_color=DOWN,
        showlegend=False,  # 범례 정리(모바일 겹침 방지)
    ), row=row["price"], col=1)
    for n in mas:
        col = f"ma{n}"
        if col in df.columns and df[col].notna().any():
            fig.add_trace(go.Scatter(x=x, y=df[col], name=f"MA{n}", mode="lines",
                                     line=dict(width=1.1, color=MA_COLORS.get(n, "#555"))),
                          row=row["price"], col=1)

    # 거래량
    # 거래량 색: 양봉(종가≥시가)=빨강 / 음봉=파랑 (한국 차트 관례)
    vol_color = [UP if c >= o else DOWN for o, c in zip(df["open"], df["close"])]
    fig.add_trace(go.Bar(x=x, y=df["volume"], name="거래량", showlegend=False,
                         marker_color=vol_color, marker_line_width=0),
                  row=row["volume"], col=1)

    # 수급
    if "supply" in row:
        fig.add_trace(go.Bar(x=x, y=df["foreign_net"], name="외인", marker_color=UP), row=row["supply"], col=1)
        fig.add_trace(go.Bar(x=x, y=df["inst_net"], name="기관", marker_color=DOWN), row=row["supply"], col=1)

    # 공매도 비중(%)
    if "short" in row:
        fig.add_trace(go.Scatter(x=x, y=df["short_ratio"], name="공매도비중", mode="lines",
                                 line=dict(width=1.2, color="#7b1fa2"), fill="tozeroy",
                                 fillcolor="rgba(123,31,162,0.12)"), row=row["short"], col=1)

    fig.update_layout(
        template="plotly_white", xaxis_rangeslider_visible=False,
        height=210 + 150 * len(panels), bargap=0.1, hovermode="x unified",
        margin=dict(l=8, r=8, t=64, b=8),
        legend=dict(orientation="h", yanchor="bottom", y=1.03, x=0,
                    font=dict(size=11)),
        dragmode=False,  # 모바일 터치 스크롤 방해 줄임
    )
    fig.update_annotations(font_size=12)  # 서브플롯 제목(겹침 완화)
    # 패널을 가로지르는 세로 가이드선(캔들↔수급 정렬 확인용). 기본은 축 라벨 숨김.
    fig.update_xaxes(showticklabels=False, showspikes=True, spikemode="across",
                     spikecolor="#999", spikethickness=1, spikedash="dot")
    # 분봉은 시간(HH:MM)만 노출 — 날짜는 숨김 유지(식별/부정행위 방지엔 무관)
    if "dt" in df.columns:
        times = pd.to_datetime(df["dt"]).dt.strftime("%H:%M").tolist()
        step = max(1, len(df) // 8)
        vals = list(range(0, len(df), step))
        fig.update_xaxes(showticklabels=True, tickmode="array", tickvals=vals,
                         ticktext=[times[i] for i in vals], tickangle=0,
                         row=len(panels), col=1)
    # 숫자 천단위 콤마 (축·호버 모두) — 한국식 표기
    fig.update_yaxes(tickformat=",", hoverformat=",")

    if reveal:
        boundary = len(h) - 0.5
        fig.add_vrect(x0=boundary, x1=len(df) - 0.5, fillcolor="gold",
                      opacity=0.12, line_width=0, row=row["price"], col=1)
        for r in range(1, len(panels) + 1):
            fig.add_vline(x=boundary, line=dict(color="#555", dash="dot", width=1), row=r, col=1)
    return fig
