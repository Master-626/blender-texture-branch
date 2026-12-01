"""Render the editable 1280×640 social cover from a real Cycles output."""
import argparse,base64,os
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parent.parent
p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,default=root/"docs/media/cover.png");a=p.parse_args()
html=(root/"docs/cover-template.html").read_text(encoding="utf8").replace("media/branched.png","data:image/png;base64,"+base64.b64encode((root/"docs/media/branched.png").read_bytes()).decode())
with sync_playwright() as pw:
    opts={"headless":True}
    if os.getenv("TEXTURE_BRANCH_CHROMIUM"):opts["executable_path"]=os.getenv("TEXTURE_BRANCH_CHROMIUM")
    b=pw.chromium.launch(**opts);pg=b.new_page(viewport={"width":1280,"height":640});pg.set_content(html);pg.locator("img").evaluate("e=>e.decode()");pg.screenshot(path=str(a.out));b.close()
