"""Exercise each rendered Streamlit page against the running local API."""
from pathlib import Path
from streamlit.testing.v1 import AppTest

root = Path(__file__).resolve().parents[1]
app = AppTest.from_file(str(root / "app/report.py")).run(timeout=30)
if app.exception:
    raise RuntimeError(str(app.exception))
for page in ["Overview","New evaluation","Run explorer","Compare runs","Test cases","How it works"]:
    app.sidebar.radio[0].set_value(page).run(timeout=30)
    if app.exception:
        raise RuntimeError(f"{page}: {app.exception}")
    print(f"PASS: rendered {page}")
print("All six dashboard pages rendered without exceptions.")
