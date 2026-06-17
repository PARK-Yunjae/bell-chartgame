"""시나리오 생성 — 게임의 한 판.

무작위 종목/시점 T를 뽑아:
  history = T까지 보이는 구간 (지표+수급 포함)
  future  = T 이후 은닉 구간 (채점 시 공개)
부정행위 방지를 위해 플레이 중에는 종목명/날짜를 가린다(public_history).
시드를 주면 동일 시나리오를 재현한다.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

import pandas as pd

from . import data_access as da
from . import indicators as ind


@dataclass
class Scenario:
    code: str
    name: str                 # 종목명 (공개 전까지 UI에서 가림)
    mode: str                 # 'daily'
    anchor: pd.Timestamp      # T = 마지막으로 보이는 봉의 날짜
    history: pd.DataFrame     # T까지 (지표+수급 포함)
    future: pd.DataFrame      # T 이후 은닉 구간
    seed: int | None
    params: dict = field(default_factory=dict)

    # ----- 채점/표시 헬퍼 ---------------------------------------------------
    def public_history(self) -> pd.DataFrame:
        """날짜/종목 식별정보를 제거한 표시용 (x축 = 0..n-1)."""
        cols = ["open", "high", "low", "close", "volume",
                "ma5", "ma20", "ma60", "ma120", "ma240",
                "support_prev_low", "support_20",
                "foreign_net", "inst_net", "indiv_net",
                "short_ratio", "short_qty"]
        cols = [c for c in cols if c in self.history.columns]
        out = self.history[cols].reset_index(drop=True)
        out.index.name = "t"
        return out

    def anchor_close(self) -> float:
        return float(self.history["close"].iloc[-1])

    def outcome(self) -> dict:
        """채점 기준이 되는 미래 요약 (다음 봉 / 구간 수익률·방향)."""
        base = self.anchor_close()
        nxt = float(self.future["close"].iloc[0])
        last = float(self.future["close"].iloc[-1])
        next_ret = (nxt / base - 1) * 100
        horizon_ret = (last / base - 1) * 100
        return {
            "next_return_pct": round(next_ret, 2),
            "next_direction": "up" if next_ret > 0 else ("down" if next_ret < 0 else "flat"),
            "horizon_return_pct": round(horizon_ret, 2),
            "horizon_max_pct": round((self.future["high"].max() / base - 1) * 100, 2),
            "horizon_min_pct": round((self.future["low"].min() / base - 1) * 100, 2),
        }


MA_WARMUP = 240  # MA240이 구간 시작점에서 부분평균이 되지 않도록 확보할 선행 봉 수


def make_daily_scenario(
    seed: int | None = None,
    lookback: int = 120,
    horizon: int = 5,
    min_turnover: float = 2e9,    # 구간 중앙값 거래대금 하한 (20억) — 유동성 필터
    require_supply: bool = True,  # 외인/기관 수급이 실제로 들어오는 종목으로 편향
    max_tries: int = 400,
) -> Scenario:
    """일봉 시나리오 1개 생성.

    - 구간 시작점 이전 MA_WARMUP봉을 확보해 MA120/240이 온전한 값이 되게 한다.
    - 유동성(min_turnover) + 수급활동(require_supply) 필터로 '텅 빈' 종목을 배제.
    - seed가 같으면 동일 종목/시점을 재현한다.
    """
    rng = random.Random(seed)
    codes = da.eligible_daily_codes()
    # 앵커 하한: 워밍업 + 표시구간을 모두 채우는 가장 이른 인덱스
    t_min = MA_WARMUP + lookback - 2
    need = t_min + 1 + horizon

    for _ in range(max_tries):
        code = rng.choice(codes)
        full = ind.enrich_daily(da.daily_with_supply(code))
        full = full[full["date"] >= da.HISTORY_START].reset_index(drop=True)
        if len(full) < need:
            continue

        # T 인덱스: 앞쪽 워밍업+lookback, 뒤쪽 horizon 확보
        t = rng.randint(t_min, len(full) - 1 - horizon)
        window = full.iloc[t - lookback + 1: t + 1]

        # 유동성/거래정지 필터
        if (window["volume"] <= 0).any():
            continue
        turnover = (window["close"] * window["volume"]).median()
        if turnover < min_turnover:
            continue
        # 수급활동 필터: 외인 또는 기관이 의미있게 들어오는 구간만 (텅 빈 패널 방지)
        if require_supply and "foreign_net" in window.columns:
            if window["foreign_net"].notna().mean() < 0.5:
                continue
            active = max(window["foreign_net"].abs().median(),
                         window["inst_net"].abs().median())
            if not (active >= 1000):  # 일평균 외인/기관 거래 < 1000주면 사실상 무수급
                continue

        history = window.reset_index(drop=True)
        future = full.iloc[t + 1: t + 1 + horizon].reset_index(drop=True)
        return Scenario(
            code=code,
            name=da.stock_name(code),
            mode="daily",
            anchor=full["date"].iloc[t],
            history=history,
            future=future,
            seed=seed,
            params={"lookback": lookback, "horizon": horizon},
        )

    raise RuntimeError(f"적합한 시나리오를 찾지 못함 (max_tries={max_tries})")


# 점심 진입 워크플로(사용자 매매 가능 시간 12~13시)에 맞춘 컷오프 구간
_CUTOFF_FROM = pd.to_datetime("11:00").time()
_CUTOFF_TO = pd.to_datetime("13:00").time()
_OVERNIGHT_EXIT = pd.to_datetime("13:00").time()  # 오버나잇: 다음날 점심까지 보유


def make_minute_scenario(
    seed: int | None = None,
    future_mode: str = "intraday",   # 'intraday'(당일 잔여) | 'overnight'(다음날 점심까지)
    min_hist_bars: int = 20,         # 5분봉 20MA 확보
    max_tries: int = 500,
) -> Scenario:
    """5분봉 시나리오 1개. 점심(11~13시)에 보고 → 당일 종가/다음날 점심까지를 예측.

    분봉 데이터는 최근 수개월치만 존재하므로 기간 다양성은 제한적이다.
    """
    rng = random.Random(seed)
    codes = da.eligible_minute_codes()

    for _ in range(max_tries):
        code = rng.choice(codes)
        m5 = da.load_minute_5min(code)
        days = sorted(pd.unique(m5["date"]))
        # 오버나잇은 다음 거래일이 필요
        hi = len(days) - (2 if future_mode == "overnight" else 1)
        if hi < 0:
            continue
        di = rng.randint(0, hi)
        day = days[di]
        day_bars = m5[m5["date"] == day].reset_index(drop=True)

        # 컷오프: 점심 구간 11~13시 중 한 봉
        tt = day_bars["dt"].dt.time
        cut_idx = day_bars.index[(tt >= _CUTOFF_FROM) & (tt <= _CUTOFF_TO)]
        if len(cut_idx) == 0 or cut_idx[0] < min_hist_bars:
            continue
        c = rng.choice(list(cut_idx[cut_idx >= min_hist_bars - 1])) if (cut_idx >= min_hist_bars - 1).any() else None
        if c is None:
            continue

        enriched = ind.enrich_minute(day_bars)
        history = enriched.iloc[: c + 1].reset_index(drop=True)

        if future_mode == "overnight":
            nxt = m5[m5["date"] == days[di + 1]]
            future = nxt[nxt["dt"].dt.time <= _OVERNIGHT_EXIT].reset_index(drop=True)
        else:
            future = day_bars.iloc[c + 1:].reset_index(drop=True)
        if len(future) < 1:
            continue

        return Scenario(
            code=code,
            name=da.stock_name(code),
            mode="minute",
            anchor=history["dt"].iloc[-1],
            history=history,
            future=future,
            seed=seed,
            params={"future_mode": future_mode, "cutoff": str(history["dt"].iloc[-1].time())},
        )

    raise RuntimeError(f"적합한 분봉 시나리오를 찾지 못함 (max_tries={max_tries})")
