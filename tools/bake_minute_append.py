"""기존 일봉 번들에 분봉 시나리오를 이어붙인다(append, 일봉 부분파일 보존).

sid/파트번호를 기존 parts 뒤에서 이어가고, 새 bars_NNN/meta_NNN 만 추가한다.
분봉은 1분봉 로드가 메모리를 많이 써서 flush마다 minute 캐시를 비운다.

실행: ..\\_venvs\\closingbell-py312\\Scripts\\python.exe -u tools/bake_minute_append.py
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


def _records(sid, scn):
    rows = []
    for role, frame in (("hist", scn.history), ("fut", scn.future)):
        ts = frame["dt"] if "dt" in frame.columns else frame["date"]
        for i in range(len(frame)):
            r = {"sid": sid, "role": role, "i": i, "ts": ts.iloc[i]}
            for c in BAR_COLS:
                r[c] = frame[c].iloc[i] if c in frame.columns else None
            rows.append(r)
    meta = {
        "sid": sid, "code": scn.code, "name": scn.name, "mode": scn.mode,
        "anchor": pd.Timestamp(scn.anchor),
        "future_mode": scn.params.get("future_mode", "daily"),
        "price_bucket": tags.price_bucket(float(scn.history["close"].iloc[-1])),
        "pattern": tags.pattern_of(scn.history),
        "period_bucket": tags.period_bucket(scn.anchor),
    }
    return rows, meta


def main(minute_target=120, per_cell=8, max_seeds=20000, stall=600):
    metas_existing = sorted(OUT.glob("meta_*.parquet"))
    start_sid = 0
    if metas_existing:
        m = pd.concat([pd.read_parquet(p) for p in metas_existing], ignore_index=True)
        start_sid = int(m["sid"].max()) + 1
    start_part = len(sorted(OUT.glob("bars_*.parquet")))
    print(f"이어붙이기 시작: start_sid={start_sid}, start_part={start_part}")

    bars, metas = [], []
    state = {"sid": start_sid, "part": start_part, "skipped": 0}

    def flush():
        if not metas:
            return
        k = state["part"]
        pd.DataFrame(bars).to_parquet(OUT / f"bars_{k:03d}.parquet", index=False)
        pd.DataFrame(metas).to_parquet(OUT / f"meta_{k:03d}.parquet", index=False)
        state["part"] += 1
        bars.clear()
        metas.clear()
        da.load_minute.cache_clear()
        da.load_minute_5min.cache_clear()
        gc.collect()
        print(f"  flush part {k} (sid={state['sid']})")

    cells = defaultdict(int)
    n, last_add = 0, 0
    for seed in range(max_seeds):
        if n >= minute_target or seed - last_add > stall:
            break
        fm = "intraday" if seed % 2 == 0 else "overnight"
        try:
            s = sc.make_minute_scenario(seed=seed, future_mode=fm)
        except RuntimeError:
            continue
        except Exception:
            state["skipped"] += 1
            continue
        key = (tags.price_bucket(float(s.history["close"].iloc[-1])), tags.pattern_of(s.history), fm)
        if cells[key] >= per_cell:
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
        if n % 30 == 0:
            print(f"  minute {n}/{minute_target} (seed {seed}, {len(cells)}셀)")
    flush()
    print(f"분봉 {n}개 추가 완료 (skip {state['skipped']}). 총 파트 {state['part']}개")


if __name__ == "__main__":
    main()
