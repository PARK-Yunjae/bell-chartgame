"""파생지표 (인과적 — 과거만 사용, 미래 누수 없음).

지지선 정의는 ClosingBell 의사결정 규칙과 동일:
  - 전일 저가(prev_low) = 1차 지지선 (훼손 시 SKIP 후보)
  - n일 최저(support_n) = 구간 지지선
"""
from __future__ import annotations

import pandas as pd


def sma(close: pd.Series, n: int) -> pd.Series:
    return close.rolling(n, min_periods=1).mean()


def prev_low(low: pd.Series) -> pd.Series:
    """전일 저가 = 시스템 1차 지지선."""
    return low.shift(1)


def rolling_support(low: pd.Series, n: int = 20) -> pd.Series:
    """직전 n일 최저가 (당일 제외)."""
    return low.shift(1).rolling(n, min_periods=1).min()


def net_flow_sum(net: pd.Series, n: int = 3) -> pd.Series:
    """수급 n일 누적 순매수 (외인/기관 연속성 판단용)."""
    return net.rolling(n, min_periods=1).sum()


# 한국 차트 관례 이동평균 (5/20/60/120/240)
MA_PERIODS = (5, 20, 60, 120, 240)


def enrich_daily(df: pd.DataFrame) -> pd.DataFrame:
    """일봉(+수급) 프레임에 표준 지표를 붙여 새 프레임 반환. 원본 비변경.

    모든 지표는 인과적이므로 전체 시계열에 한 번 계산한 뒤 구간을 잘라 써야
    구간 시작점의 이동평균이 올바르다. (MA240은 시작 240봉 확보 필요 — scenario에서 워밍업)
    """
    out = df.copy()
    for n in MA_PERIODS:
        out[f"ma{n}"] = sma(out["close"], n)
    out["support_prev_low"] = prev_low(out["low"])
    out["support_20"] = rolling_support(out["low"], 20)
    out["chg_pct"] = out["close"].pct_change() * 100
    if "foreign_net" in out.columns:
        out["foreign_net_3d"] = net_flow_sum(out["foreign_net"], 3)
    if "inst_net" in out.columns:
        out["inst_net_3d"] = net_flow_sum(out["inst_net"], 3)
    return out


def enrich_minute(df: pd.DataFrame) -> pd.DataFrame:
    """5분봉 프레임에 5분봉 5/20 이동평균을 붙인다 (20MA = 사용자 시스템의 핵심 신호)."""
    out = df.copy()
    out["ma5"] = sma(out["close"], 5)
    out["ma20"] = sma(out["close"], 20)
    return out
