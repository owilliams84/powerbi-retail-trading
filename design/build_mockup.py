"""Inject design/answer_key.json into the mockup and screenshot each page with headless Edge.

    python -I design\\build_mockup.py          # writes design\\mockup.html and design\\mockup_p1..3.png
"""

import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

data = json.loads((HERE / "answer_key.json").read_text(encoding="utf-8"))
html = (HERE / "mockup.src.html").read_text(encoding="utf-8").replace("/*DATA*/null", json.dumps(data))
out = HERE / "mockup.html"
out.write_text(html, encoding="utf-8")
for p in (1, 2, 3):
    png = HERE / f"mockup_p{p}.png"
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1440,900",
                    f"--screenshot={png}", f"{out.as_uri()}?p={p}"], check=True, capture_output=True, timeout=120)
    print("wrote", png)
