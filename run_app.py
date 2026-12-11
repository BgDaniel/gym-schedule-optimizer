"""Start the Streamlit app from a plain Python script.

Run or debug this file directly from the IDE (PyCharm: Run/Debug 'run_app'):
breakpoints in app/ and gym_schedule/ are hit. Extra command-line arguments
are passed on to `streamlit run`, e.g. `--server.port 8502`.
"""
import sys
from pathlib import Path

from streamlit.web import cli as stcli

ROOT = Path(__file__).resolve().parent

if __name__ == "__main__":
    sys.argv = [
        "streamlit", "run", str(ROOT / "app" / "streamlit_app.py"),
        "--server.port", "8501",
        "--server.runOnSave", "true",
        "--server.headless", "false",
        *sys.argv[1:],
    ]
    sys.exit(stcli.main())
