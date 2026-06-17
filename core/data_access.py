"""데이터 접근 계층 (읽기 전용).

원천 경로:
  daily  : data/market/daily_ohlcv/<code>.parquet      [date, open, high, low, close, volume]
  minute : data/market/minute_ohlcv/<code>.parquet     [dt, open, high, low, close, volume, acc_volume]
  supply : data/market/supply/investor_detail_ka10059/<code>.parquet
  short  : data/market/supply/short_sale/<code>.parquet  (trde_wght=공매도비중%, shrts_qty=공매도수량)
  mapping: data/market/universe/stock_mapping.csv      (UTF-8 인코딩)

2026-06-16 실데이터 검증으로 확정된 수급 의미:
  frgnr_invsr / orgn / ind_invsr = 순매수 주식수(주), 부호 + 순매수 / - 순매도
  flu_rt = 등락률 x 100 (584 == +5.84%),  pred_pre = 전일대비(원)
  조인키: daily.date('YYYY-MM-DD') <-> supply.dt('YYYYMMDD')
"""
from __future__ import annotations

import functools
from pathlib import Path

import pandas as pd

DATA_ROOT = Path(r"C:\Coding\data\market")
DAILY_DIR = DATA_ROOT / "daily_ohlcv"
MINUTE_DIR = DATA_ROOT / "minute_ohlcv"
SUPPLY_DIR = DATA_ROOT / "supply" / "investor_detail_ka10059"
SHORT_DIR = DATA_ROOT / "supply" / "short_sale"
MAPPING_CSV = DATA_ROOT / "universe" / "stock_mapping.csv"

# 데이터 정책 기준점: ±30% 상한가 완화 시행일. 이전 데이터는 시뮬 왜곡 방지로 미사용.
HISTORY_START = pd.Timestamp("2015-06-15")

# 정규장 시간 (분봉 시나리오에서 시간외 제외용)
SESSION_OPEN = pd.to_datetime("09:00").time()
SESSION_CLOSE = pd.to_datetime("15:30").time()

# 수급 원천 컬럼 -> 엔진 표준 컬럼
_SUPPLY_RENAME = {
    "frgnr_invsr": "foreign_net",  # 외국인 순매수(주)
    "orgn": "inst_net",            # 기관 순매수(주)
    "ind_invsr": "indiv_net",      # 개인 순매수(주)
}


# ----------------------------------------------------------------------------- 종목 메타
@functools.lru_cache(maxsize=1)
def stock_mapping() -> pd.DataFrame:
    """code -> name/market/listing_date 등. (파일은 UTF-8; BOM 대비 utf-8-sig)"""
    df = pd.read_csv(MAPPING_CSV, dtype=str, encoding="utf-8-sig")
    df["code"] = df["code"].str.strip()
    return df.set_index("code")


def stock_name(code: str) -> str:
    m = stock_mapping()
    if code in m.index:
        return str(m.loc[code, "name"])
    return code


@functools.lru_cache(maxsize=1)
def _daily_codes() -> tuple[str, ...]:
    return tuple(sorted(p.stem for p in DAILY_DIR.glob("*.parquet")))


@functools.lru_cache(maxsize=1)
def _supply_codes() -> tuple[str, ...]:
    return tuple(sorted(p.stem for p in SUPPLY_DIR.glob("*.parquet")))


@functools.lru_cache(maxsize=1)
def _minute_codes() -> tuple[str, ...]:
    return tuple(sorted(p.stem for p in MINUTE_DIR.glob("*.parquet")))


@functools.lru_cache(maxsize=1)
def eligible_daily_codes() -> tuple[str, ...]:
    """일봉 + 수급이 모두 존재하는 종목 (정렬됨 = 시드 재현성 보장)."""
    return tuple(sorted(set(_daily_codes()) & set(_supply_codes())))


@functools.lru_cache(maxsize=1)
def eligible_minute_codes() -> tuple[str, ...]:
    """분봉 + 일봉(종목명용)이 모두 존재하는 종목."""
    return tuple(sorted(set(_minute_codes()) & set(_daily_codes())))


# ----------------------------------------------------------------------------- 로더
@functools.lru_cache(maxsize=512)
def load_daily(code: str) -> pd.DataFrame:
    """일봉. date는 datetime64, 날짜 오름차순. (캐시된 원본 — 수정 금지, 슬라이스 시 copy)"""
    df = pd.read_parquet(DAILY_DIR / f"{code}.parquet")
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values("date").reset_index(drop=True)


@functools.lru_cache(maxsize=256)
def load_minute(code: str, regular_only: bool = True) -> pd.DataFrame:
    """분봉. dt는 datetime64. regular_only면 정규장(09:00~15:30)만."""
    df = pd.read_parquet(MINUTE_DIR / f"{code}.parquet")
    df["dt"] = pd.to_datetime(df["dt"])
    if regular_only:
        t = df["dt"].dt.time
        df = df[(t >= SESSION_OPEN) & (t <= SESSION_CLOSE)]
    return df.sort_values("dt").reset_index(drop=True)


@functools.lru_cache(maxsize=128)
def load_minute_5min(code: str) -> pd.DataFrame:
    """1분봉 -> 5분봉 리샘플. [dt, date, open, high, low, close, volume]."""
    s = load_minute(code, regular_only=True).set_index("dt")
    agg = (s.resample("5min", label="left", closed="left")
            .agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
                 close=("close", "last"), volume=("volume", "sum"))
            .dropna(subset=["open"]).reset_index())
    agg["date"] = agg["dt"].dt.normalize()
    return agg


@functools.lru_cache(maxsize=512)
def load_supply(code: str) -> pd.DataFrame:
    """수급. date(datetime64) + foreign_net/inst_net/indiv_net(주) + flu_rt."""
    df = pd.read_parquet(SUPPLY_DIR / f"{code}.parquet")
    df["date"] = pd.to_datetime(df["dt"].astype(str), format="%Y%m%d")
    keep = {"date": "date", "flu_rt": "flu_rt", **_SUPPLY_RENAME}
    cols = {src: dst for src, dst in keep.items() if src in df.columns}
    out = df[list(cols)].rename(columns=cols)
    for c in ("foreign_net", "inst_net", "indiv_net", "flu_rt"):
        if c in out.columns:
            out[c] = pd.to_numeric(out[c], errors="coerce")
    return out.sort_values("date").reset_index(drop=True)


@functools.lru_cache(maxsize=512)
def load_short_sale(code: str) -> pd.DataFrame | None:
    """공매도. trde_wght=공매도 비중(%), shrts_qty=공매도 수량. 파일 없으면 None.

    원천값은 부호 포함 문자열('+2.65')이라 to_numeric로 정규화.
    """
    path = SHORT_DIR / f"{code}.parquet"
    if not path.exists():
        return None
    df = pd.read_parquet(path)
    out = pd.DataFrame({"date": pd.to_datetime(df["dt"].astype(str), format="%Y%m%d")})
    out["short_ratio"] = pd.to_numeric(df.get("trde_wght"), errors="coerce")     # 공매도 비중(%)
    out["short_qty"] = pd.to_numeric(df.get("shrts_qty"), errors="coerce")        # 공매도 수량(주)
    out["short_bal_qty"] = pd.to_numeric(df.get("ovr_shrts_qty"), errors="coerce")  # 공매도 잔고(주)
    return out.sort_values("date").reset_index(drop=True)


@functools.lru_cache(maxsize=256)
def daily_with_supply(code: str) -> pd.DataFrame:
    """일봉 + 수급(외인/기관/개인) + 공매도 좌측조인. 없는 날/없는 소스는 NaN."""
    d = load_daily(code)
    out = d.merge(load_supply(code), on="date", how="left")
    short = load_short_sale(code)
    if short is not None:
        out = out.merge(short, on="date", how="left")
    return out.sort_values("date").reset_index(drop=True)
