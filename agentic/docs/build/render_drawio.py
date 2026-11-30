"""Render each page of a .drawio file to PNG with the diagrams.net viewer in headless Chrome (needs playwright).
usage: python render_drawio.py ../Shield_agentic_architecture.drawio ../img hld lld runtime gke learning"""
import html, json, sys
import xml.etree.ElementTree as ET
from pathlib import Path
from playwright.sync_api import sync_playwright

import tempfile
HERE = Path(tempfile.mkdtemp())
src, out = Path(sys.argv[1]), Path(sys.argv[2])
names = sys.argv[3:]
out.mkdir(parents=True, exist_ok=True)
root = ET.parse(src).getroot()
diagrams = root.findall("diagram")
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    for i, d in enumerate(diagrams):
        one = ET.Element("mxfile"); one.append(d)
        xml = ET.tostring(one, encoding="unicode")
        cfg = {"xml": xml, "nav": False, "toolbar": "", "lightbox": False, "resize": False, "zoom": 1, "border": 10}
        page = HERE / f"_p{i}.html"
        page.write_text(f"""<!doctype html><html><head><meta charset="utf-8"><style>body{{margin:0;background:#fff}}</style></head>
<body><div id="g" class="mxgraph" data-mxgraph="{html.escape(json.dumps(cfg))}"></div>
<script src="https://viewer.diagrams.net/js/viewer-static.min.js"></script></body></html>""")
        model = d.find("mxGraphModel")
        w, h = int(model.get("pageWidth", 1700)), int(model.get("pageHeight", 1100))
        pg = b.new_page(viewport={"width": w + 60, "height": h + 60}, device_scale_factor=float(__import__("os").environ.get("SCALE", "1.5")))
        errs = []
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.goto(page.as_uri()); pg.wait_for_timeout(2500)
        name = names[i] if i < len(names) else f"page{i+1}"
        pg.locator("#g svg").first.screenshot(path=str(out / f"{name}.png"))
        print("rendered", d.get("name"), "->", name, "errors:", errs[:3])
        pg.close()
    b.close()
