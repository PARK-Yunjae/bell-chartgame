# 📈 차트 미래시 (bell-chartgame)

국내 주식 실데이터로 **차트를 보고 미래를 예측·판단**하는 학습 게임.

- **일봉 · 방향 예측** — 120일 차트 보고 다음날 종가 방향
- **일봉 · 의사결정** — BUY/WAIT/SKIP (지지선·20일선·외인/기관 수급 기준) + 복기
- **분봉 · 당일/오버나잇** — 점심에 보고 당일 종가 / 다음날 점심까지 예측 (5분봉 20MA)
- 정보 밀도 토글(순수차트 → 수급 → 공매도), 주가대·차트패턴 다양성 필터

## 구조
```
core/        엔진(UI 비의존): data_access, indicators, scenario, scoring, decision, tags, bundle
ui_streamlit/ Streamlit UI (app.py, chart.py)
tools/       bake_scenarios.py — 다양성 시나리오 번들 굽기(로컬, 전체 데이터 필요)
data_bundle/ 미리 구운 시나리오(bars/meta.parquet) — 배포 시 이것만 있으면 됨
tests/       phase1~4 검증
```

## 로컬 실행
```powershell
# 1) (최초 1회) 전체 데이터에서 번들 굽기
..\_venvs\closingbell-py312\Scripts\python.exe tools/bake_scenarios.py
# 2) 실행
run_game.bat   # 또는
..\_venvs\closingbell-py312\Scripts\streamlit.exe run ui_streamlit/app.py
```
번들이 없으면 로컬 원천 데이터(`C:\Coding\data`)에서 즉석 생성한다.

## 배포 (Streamlit Community Cloud · 무료)
1. 이 폴더를 GitHub 레포로 push (`data_bundle/` 포함 — 작음).
2. share.streamlit.io → New app → 레포 선택, **Main file path = `streamlit_app.py`**.
3. 자동 빌드 후 무료 URL 발급 (PC/모바일 브라우저).

> 클라우드엔 원천 6.9GB가 없으므로 **`data_bundle/`가 데이터 소스**다.
> 더 다양하게 만들려면 로컬에서 `bake_scenarios.py`를 다시 돌려 번들을 갱신·재push.
