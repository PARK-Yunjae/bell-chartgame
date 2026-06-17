"""미리 구운 시나리오 번들 로더 (배포 환경의 데이터 소스).

data_bundle/{bars,meta}.parquet 만 있으면 동작 — 원천 6.9GB 불필요.
태그(주가/패턴/모드/미래모드)로 필터링해 샘플링한다.
"""
from __future__ import annotations

import functools
import random
from pathlib import Path

import pandas as pd

from .scenario import Scenario

BUNDLE_DIR = Path(__file__).resolve().parents[1] / "data_bundle"
_DROP = ["sid", "role", "i"]


def available() -> bool:
    return (BUNDLE_DIR / "bars.parquet").exists() and (BUNDLE_DIR / "meta.parquet").exists()


@functools.lru_cache(maxsize=1)
def _load():
    bars = pd.read_parquet(BUNDLE_DIR / "bars.parquet")
    meta = pd.read_parquet(BUNDLE_DIR / "meta.parquet")
    return bars, meta


def meta_table() -> pd.DataFrame:
    return _load()[1]


def _frame(b, role, mode):
    f = b[b["role"] == role].sort_values("i").reset_index(drop=True).drop(columns=_DROP)
    return f.rename(columns={"ts": "dt" if mode == "minute" else "date"})


def scenario_by_sid(sid: int) -> Scenario:
    bars, meta = _load()
    m = meta[meta["sid"] == sid].iloc[0]
    b = bars[bars["sid"] == sid]
    return Scenario(
        code=m["code"], name=m["name"], mode=m["mode"],
        anchor=pd.Timestamp(m["anchor"]),
        history=_frame(b, "hist", m["mode"]),
        future=_frame(b, "fut", m["mode"]),
        seed=None,
        params={"future_mode": m["future_mode"]},
    )


def sample(rng=None, mode=None, future_mode=None, price_bucket=None, pattern=None) -> Scenario:
    """필터에 맞는 시나리오 무작위 1개. 맞는 게 없으면 필터를 완화해 전체에서."""
    rng = rng or random
    _, meta = _load()
    m = meta
    for col, val in (("mode", mode), ("future_mode", future_mode),
                     ("price_bucket", price_bucket), ("pattern", pattern)):
        if val and val != "전체":
            filtered = m[m[col] == val]
            if len(filtered):
                m = filtered
    sid = int(rng.choice(m["sid"].tolist()))
    return scenario_by_sid(sid)
