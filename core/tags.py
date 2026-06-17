"""시나리오 다양성 태깅 — 주가별 / 기간별 / 차트패턴별.

베이커(층화 추출)와 앱(필터)에서 공용으로 쓴다.
"""
from __future__ import annotations

import pandas as pd

PRICE_BUCKETS = ["동전주(<1천)", "저가(1~5천)", "중가(5~3만)", "고가(3~10만)", "초고가(>10만)"]
PATTERNS = ["상승추세", "하락추세", "고변동", "횡보"]
PERIODS = ["2016-2018", "2019-2021", "2022-2023", "2024-2026"]


def price_bucket(close: float) -> str:
    if close < 1_000:
        return PRICE_BUCKETS[0]
    if close < 5_000:
        return PRICE_BUCKETS[1]
    if close < 30_000:
        return PRICE_BUCKETS[2]
    if close < 100_000:
        return PRICE_BUCKETS[3]
    return PRICE_BUCKETS[4]


def pattern_of(history: pd.DataFrame) -> str:
    """표시 구간의 추세/변동성으로 차트 성격 분류."""
    c = history["close"]
    ret = (c.iloc[-1] / c.iloc[0] - 1) * 100
    vol = c.pct_change().std() * 100
    if ret > 20:
        return "상승추세"
    if ret < -20:
        return "하락추세"
    if vol > 4:
        return "고변동"
    return "횡보"


def period_bucket(anchor) -> str:
    y = pd.Timestamp(anchor).year
    if y <= 2018:
        return PERIODS[0]
    if y <= 2021:
        return PERIODS[1]
    if y <= 2023:
        return PERIODS[2]
    return PERIODS[3]
