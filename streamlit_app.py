"""Streamlit Community Cloud 진입점.

배포 시 'Main file path'를 이 파일(streamlit_app.py)로 지정하면 된다.
실제 앱은 ui_streamlit/app.py.
"""
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
runpy.run_path(str(ROOT / "ui_streamlit" / "app.py"), run_name="__main__")
