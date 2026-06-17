"""다양성 시나리오 번들 굽기 (로컬 전용 — 전체 데이터 필요).

칸(층화): 일봉=주가대×차트패턴, 분봉=주가대×패턴×미래모드. 기간은 태그로만 기록.
메모리 바운드: BATCH개마다 부분파일(bars_NNN/meta_NNN)로 flush + 캐시 clear + gc.
→ 크래시가 나도 flush된 부분 번들은 보존되어 그대로 사용 가능.

실행: ..\\_venvs\\closingbell-py312\\Scripts\\python.exe -u tools/bake_scenarios.py
"""
from __future__ import annotations

import gc
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import data_access as da   # noqa: E402
from core import scenario as sc       # noqa: E402
from core import tags                  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data_bundle"
BATCH = 30
BAR_COLS = ["open", "high", "low", "close", "volume",
            "ma5", "ma20", "ma60", "ma120", "ma240",
            "support_prev_low", "support_20",
            "foreign_net", "inst_net", "indiv_net", "short_ratio"]
_CACHES = ("load_daily", "load_supply", "load_short_sale",
           "daily_with_supply", "load_minute", "load_minute_5min")


def _records(sid, scn):
    rows = []
    for role, frame in (("hist", scn.history), ("fut", scn.future)):
        ts = frame["dt"] if "dt" in frame.columns else frame["date"]
        for i in range(len(frame)):
            r = {"sid": sid, "role": role, "i": i, "ts": ts.iloc[i]}
            for c in BAR_COLS:
                r[c] = frame[c].iloc[i] if c in frame.columns else None
            rows.append(r)
    last_close = float(scn.history["close"].iloc[-1])
    meta = {
        "sid": sid, "code": scn.code, "name": scn.name, "mode": scn.mode,
        "anchor": pd.Timestamp(scn.anchor),
        "future_mode": scn.params.get("future_mode", "daily"),
        "price_bucket": tags.price_bucket(last_close),
        "pattern": tags.pattern_of(scn.history),
        "period_bucket": tags.period_bucket(scn.anchor),
    }
    return rows, meta


def bake(daily_target=200, minute_target=120,
         per_cell_daily=20, per_cell_minute=8,
         max_seeds=30000, stall=800):
    OUT.mkdir(exist_ok=True)
    for old in list(OUT.glob("bars_*.parquet")) + list(OUT.glob("meta_*.parquet")):
        old.unlink()  # 이전 부분파일 정리

    bars, metas = [], []
    state = {"sid": 0, "skipped": 0, "part": 0}

    def flush():
        if not metas:
            return
        k = state["part"]
        pd.DataFrame(bars).to_parquet(OUT / f"bars_{k:03d}.parquet", index=False)
        pd.DataFrame(metas).to_parquet(OUT / f"meta_{k:03d}.parquet", index=False)
        state["part"] += 1
        bars.clear()
        metas.clear()
        for name in _CACHES:
            getattr(da, name).cache_clear()
        gc.collect()
        print(f"    flush part {k} (누적 sid={state['sid']})")

    def run(kind, target, per_cell, key_fn, gen_fn):
        cells = defaultdict(int)
        n, last_add = 0, 0
        for seed in range(max_seeds):
            if n >= target or seed - last_add > stall:
                break
            try:
                s = gen_fn(seed)
            except RuntimeError:
                continue
            except Exception:                 # 안전 skip (catchable 한정)
                state["skipped"] += 1
                continue
            ok, key = key_fn(s)
            if not ok or cells[key] >= per_cell:
                continue
            cells[key] += 1
            last_add = seed
            rows, meta = _records(state["sid"], s)
            bars.extend(rows)
            metas.append(meta)
            state["sid"] += 1
            n += 1
            if len(metas) >= BATCH:
                flush()
            if n % 50 == 0:
                print(f"  {kind} {n}/{target} (seed {seed}, {len(cells)}셀)")
        flush()
        print(f"{kind} 완료: {n}개 ({len(cells)}셀)")

    def daily_key(s):
        h = s.history
        if "short_ratio" not in h.columns or h["short_ratio"].notna().mean() < 0.5:
            return False, None
        return True, (tags.price_bucket(float(h["close"].iloc[-1])), tags.pattern_of(h))

    def minute_key(s):
        return True, (tags.price_bucket(float(s.history["close"].iloc[-1])),
                      tags.pattern_of(s.history), s.params["future_mode"])

    print("[일봉]")
    run("daily", daily_target, per_cell_daily, daily_key,
        lambda seed: sc.make_daily_scenario(seed=seed, lookback=250, horizon=5))
    print("[분봉]")
    run("minute", minute_target, per_cell_minute, minute_key,
        lambda seed: sc.make_minute_scenario(seed=seed,
                                             future_mode="intraday" if seed % 2 == 0 else "overnight"))

    parts = sorted(OUT.glob("bars_*.parquet"))
    size_mb = sum(p.stat().st_size for p in parts
                  + sorted(OUT.glob("meta_*.parquet"))) / 1e6
    meta_all = pd.concat([pd.read_parquet(p) for p in sorted(OUT.glob("meta_*.parquet"))],
                         ignore_index=True) if parts else pd.DataFrame()
    print(f"\n번들 저장: {OUT}  ({size_mb:.1f} MB)  시나리오 {state['sid']}개, "
          f"부분파일 {len(parts)}개 (skip {state['skipped']})")
    if len(meta_all):
        print("[다양성 분포]")
        print(" 주가:", meta_all["price_bucket"].value_counts().to_dict())
        print(" 패턴:", meta_all["pattern"].value_counts().to_dict())
        print(" 기간:", meta_all["period_bucket"].value_counts().to_dict())
        print(" 모드:", meta_all["mode"].value_counts().to_dict(),
              "| 분봉미래:", meta_all[meta_all["mode"] == "minute"]["future_mode"].value_counts().to_dict())


if __name__ == "__main__":
    bake()
