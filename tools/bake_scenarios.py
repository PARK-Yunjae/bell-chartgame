"""다양성 시나리오 번들 굽기 (로컬 전용 — 전체 데이터 필요).

주가별 × 차트패턴별 × 기간별(일봉) / × 미래모드(분봉)로 층화 추출하여
data_bundle/{bars,meta}.parquet 으로 저장한다. 클라우드 앱은 이 번들만 읽는다.

실행:
  cd C:\\Coding\\projects\\bell-chartgame
  ..\\_venvs\\closingbell-py312\\Scripts\\python.exe tools/bake_scenarios.py
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import scenario as sc      # noqa: E402
from core import tags                 # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data_bundle"
BAR_COLS = ["open", "high", "low", "close", "volume",
            "ma5", "ma20", "ma60", "ma120", "ma240",
            "support_prev_low", "support_20",
            "foreign_net", "inst_net", "indiv_net", "short_ratio"]


def _records(sid, scn):
    """시나리오를 (bars 행들, meta 행) 으로 직렬화."""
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


def bake(daily_target=300, minute_target=150,
         per_cell_daily=4, per_cell_minute=6,
         max_daily_seeds=6000, max_minute_seeds=4000):
    bars, metas = [], []
    sid = 0
    skipped = 0  # 수집 중 half-write 파일 등 읽기 실패로 건너뛴 횟수

    # ---- 일봉: 주가 × 패턴 × 기간 층화 ----
    cells = defaultdict(int)
    n = 0
    for seed in range(max_daily_seeds):
        if n >= daily_target:
            break
        try:
            s = sc.make_daily_scenario(seed=seed, lookback=250, horizon=5)
        except RuntimeError:
            continue
        except Exception:   # 데이터 수집과 동시 실행 시 읽기 실패 → 안전하게 skip
            skipped += 1
            continue
        # 완전 데이터(공매도 포함)만
        if "short_ratio" not in s.history.columns or s.history["short_ratio"].notna().mean() < 0.5:
            continue
        last = float(s.history["close"].iloc[-1])
        key = (tags.price_bucket(last), tags.pattern_of(s.history), tags.period_bucket(s.anchor))
        if cells[key] >= per_cell_daily:
            continue
        cells[key] += 1
        rows, meta = _records(sid, s)
        bars += rows
        metas.append(meta)
        sid += 1
        n += 1
        if n % 50 == 0:
            print(f"  daily {n}/{daily_target} (seed {seed})")
    print(f"daily 완료: {n}개, {len(cells)}개 셀")

    # ---- 분봉: 주가 × 패턴 × 미래모드 ----
    cellsm = defaultdict(int)
    nm = 0
    for seed in range(max_minute_seeds):
        if nm >= minute_target:
            break
        fm = "intraday" if seed % 2 == 0 else "overnight"
        try:
            s = sc.make_minute_scenario(seed=seed, future_mode=fm)
        except RuntimeError:
            continue
        except Exception:
            skipped += 1
            continue
        last = float(s.history["close"].iloc[-1])
        key = (tags.price_bucket(last), tags.pattern_of(s.history), fm)
        if cellsm[key] >= per_cell_minute:
            continue
        cellsm[key] += 1
        rows, meta = _records(sid, s)
        bars += rows
        metas.append(meta)
        sid += 1
        nm += 1
        if nm % 50 == 0:
            print(f"  minute {nm}/{minute_target} (seed {seed})")
    print(f"minute 완료: {nm}개, {len(cellsm)}개 셀")

    OUT.mkdir(exist_ok=True)
    bars_df = pd.DataFrame(bars)
    meta_df = pd.DataFrame(metas)
    bars_df.to_parquet(OUT / "bars.parquet", index=False)
    meta_df.to_parquet(OUT / "meta.parquet", index=False)

    size_mb = sum((OUT / f).stat().st_size for f in ("bars.parquet", "meta.parquet")) / 1e6
    print(f"\n번들 저장: {OUT}  ({size_mb:.1f} MB)  시나리오 {sid}개, bars {len(bars_df):,}행 (읽기실패 skip {skipped})")
    print("\n[다양성 분포]")
    print("주가:", meta_df["price_bucket"].value_counts().to_dict())
    print("패턴:", meta_df["pattern"].value_counts().to_dict())
    print("기간:", meta_df["period_bucket"].value_counts().to_dict())
    print("모드:", meta_df["mode"].value_counts().to_dict(),
          "| 분봉 미래:", meta_df[meta_df["mode"] == "minute"]["future_mode"].value_counts().to_dict())


if __name__ == "__main__":
    bake()
