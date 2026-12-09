"""Run against:  python tests/run_mock_site.py --nokey   (no AI key configured)"""
import re, sys
from playwright.sync_api import sync_playwright
ok = 0
def check(n, c, x=""):
    global ok; print(("PASS " if c else "FAIL ") + n + (f" [{x}]" if x and not c else "")); ok += bool(c)
T = lambda pg, s: re.sub(r"\s+", " ", pg.inner_text(s))
errs = []
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 900}); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://127.0.0.1:5000"); pg.wait_for_selector("#popular .card", timeout=10000)
    pg.click("nav button[data-p=assistant]"); pg.wait_for_function("document.querySelector('#cnote').innerText.includes('Checked')", timeout=8000)
    n = T(pg, "#cnote")
    check("no key: assistant page says it is not set up", "not set up" in n)
    check("no key: says WHERE .env is expected and whether it was found", ".env file" in n and ".env" in n and "found" in n.lower())
    check("no key: says Gemini/OpenAI key not detected + to restart after editing", "Gemini key not detected" in n and "OpenAI key not detected" in n and "py api.py" in n)
    pg.fill("#cin", "hello"); pg.press("#cin", "Enter"); pg.wait_for_timeout(1500)
    check("no key: sending a message gives a clear setup message, no fake reply", "not set up" in T(pg, "#chat") and "[gemini]" not in T(pg, "#chat"))
    pg.click("#fab"); check("no key: floating assistant explains the same", "not set up" in T(pg, "#dnote"))
    pg.click("#drawer button:has-text('Close')"); pg.click("nav button[data-p=explore]"); pg.wait_for_selector("#dgrid .card")
    check("no key: the rest of the website still works", pg.eval_on_selector_all("#dgrid .card", "e=>e.length") == 8)
    b.close()
check("no JS errors", not errs, errs[:3]); print(f"\n{ok} checks passed")
