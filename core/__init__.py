"""bell-chartgame 엔진 코어.

UI(Streamlit/웹)와 분리된 순수 파이썬 계층.
데이터는 읽기 전용으로만 접근한다. (data/ 원천 수정 금지)
"""

from . import data_access, indicators, scenario, scoring, decision  # noqa: F401
