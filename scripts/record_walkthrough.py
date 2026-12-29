"""Record the README's walkthrough GIF and site screenshots from the real site.

It serves `site/` on a free local port, drives it in headless Edge (or Chromium)
and writes:

    docs/demo.gif          the Replay at real speed (1x), with a caption per step
    docs/tour/*.png        one screenshot per section of the site

Nothing is called live: the site only reads the saved debates in `site/data.js`,
so re-running this costs nothing and the pictures cannot drift from the page.

The tools are only needed to refresh these pictures, so they are not in
requirements.txt:

    pip install playwright pillow
    python scripts/record_walkthrough.py [--out docs] [--ticker NVDA]

Edge is used if it is installed; otherwise run `playwright install chromium`.
The Replay runs on a fake clock, so the timing does not depend on how fast this
machine is: each GIF frame is exactly STEP_MS of Replay time.
"""
import argparse
import functools
import http.server
import io
import threading
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent

GIF_VIEWPORT = (1000, 640)   # CSS pixels: keeps the two-column layout
GIF_WIDTH = 880              # output width; the README shows it at 800
TOUR_VIEWPORT = (1280, 800)
STEP_MS = 500                # Replay time between frames
SLOWDOWN = 1.4               # each frame is shown this much longer than it took
SETTLE_MS = 380              # real time for CSS transitions and smooth scrolling

CAPTIONS = [
    ("Start", "Pick a company and press Watch this debate. It plays a saved debate; nothing is called live."),
    ("1/5", "The bull analyst argues from the filing and backs each claim with a verbatim quote."),
    ("2/5", "Code, not a model, then searches the 10-K for that exact quote."),
    ("3/5", "Found: the passage is shown highlighted. An altered number would be rejected here."),
    ("4/5", "The bear analyst answers the same way, and every one of its quotes is checked too."),
    ("5/5", "After round 2 the judge scores evidence, logic and responsiveness and picks a winner."),
]

STATE_JS = """() => {
  const q = (s) => document.querySelectorAll(s).length;
  const st = document.querySelector('#rp-status');
  return {
    turns: q('#transcript .turn'),
    waiting: q('#transcript .badge.wait'),
    ok: q('#transcript .badge.ok'),
    found: q('#transcript .found'),
    done: !!st && /Replay finished/.test(st.textContent),
  };
}"""


def serve(directory):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    handler = functools.partial(Quiet, directory=str(directory))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d/" % httpd.server_address[1]


def launch(p):
    try:
        return p.chromium.launch(channel="msedge", headless=True)
    except Exception:
        return p.chromium.launch(headless=True)


def font(size, bold=False):
    names = ["segoeuib.ttf", "arialbd.ttf"] if bold else ["segoeui.ttf", "arial.ttf"]
    for name in names + ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def open_page(browser, url, viewport, fake_clock):
    page = browser.new_page(viewport={"width": viewport[0], "height": viewport[1]})
    if fake_clock:
        page.clock.install(time=datetime(2026, 1, 1, 12, 0, 0))
    page.goto(url, wait_until="networkidle")
    page.wait_for_timeout(600)
    return page


def pick_company(page, ticker):
    page.get_by_role("button", name=ticker, exact=True).click()
    page.wait_for_timeout(300)


def scroll_to(page, selector, offset=0):
    page.evaluate(
        "([s, o]) => window.scrollTo(0, document.querySelector(s).getBoundingClientRect().top + scrollY - o)",
        [selector, offset])
    page.wait_for_timeout(SETTLE_MS)


def png(page, path, clip=None):
    """Save a screenshot as an optimised true-colour PNG (palette PNGs shift the brand blue)."""
    raw = page.screenshot(clip=clip)
    Image.open(io.BytesIO(raw)).convert("RGB").save(path, optimize=True)
    print("  wrote %s (%d KB)" % (path.name, path.stat().st_size // 1024))


def caption_frame(raw, chip, text):
    img = Image.open(io.BytesIO(raw)).convert("RGB")
    img = img.resize((GIF_WIDTH, round(img.height * GIF_WIDTH / img.width)), Image.Resampling.LANCZOS)
    w, h = img.size
    bar = 52
    over = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    d.rectangle([0, h - bar, w, h], fill=(17, 17, 17, 238))
    chip_w = 58
    d.rounded_rectangle([14, h - bar + 12, 14 + chip_w, h - bar + 40], radius=14, fill=(43, 108, 212, 255))
    d.text((14 + chip_w // 2, h - bar + 26), chip, font=font(14, True), fill="white", anchor="mm")
    d.text((14 + chip_w + 14, h - bar + 26), text, font=font(16), fill="white", anchor="lm")
    return Image.alpha_composite(img.convert("RGBA"), over).convert("RGB")


def replay_stage(s):
    """Which caption the page is ready for, from what is on screen."""
    if s["found"] >= 4 and s["turns"] >= 2:
        return 4
    if s["turns"] >= 2:
        return 4
    if s["found"] >= 1:
        return 3
    if s["waiting"] or s["ok"]:
        return 2
    return 1 if s["turns"] >= 1 else 0


def start_replay(page, ticker):
    pick_company(page, ticker)
    scroll_to(page, "#replay-bar", 96)


def record_gif(browser, url, out, ticker):
    page = open_page(browser, url, GIF_VIEWPORT, fake_clock=True)
    start_replay(page, ticker)
    frames, durations = [], []

    def add(raw, stage, hold_ms):
        chip, text = CAPTIONS[stage]
        frames.append(caption_frame(raw, chip, text))
        durations.append(int(hold_ms))

    add(page.screenshot(), 0, 2600)
    page.clock.pause_at(datetime(2026, 1, 1, 12, 0, 5))
    page.get_by_role("button", name="Watch this debate").click()
    stage, elapsed = 0, 0
    while elapsed < 90_000:
        page.clock.run_for(STEP_MS)
        elapsed += STEP_MS
        page.wait_for_timeout(SETTLE_MS)
        s = page.evaluate(STATE_JS)
        new = max(stage, replay_stage(s))
        hold = STEP_MS * SLOWDOWN + (900 if new != stage else 0)
        add(page.screenshot(), new, hold)
        stage = new
        if s["turns"] >= 2 and s["found"] >= 5:
            break
    # finish: skip to the end and show the judge's verdict beside the transcript
    page.get_by_role("button", name="Skip to end").click()
    page.wait_for_timeout(SETTLE_MS)
    scroll_to(page, "#panel", 96)
    add(page.screenshot(), 5, 5500)
    page.close()

    first = frames[0].quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    rest = [f.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for f in frames[1:]]
    first.save(out, save_all=True, append_images=rest, duration=durations, loop=0, optimize=True)
    total = sum(durations) / 1000
    print("  wrote %s: %d frames, %.0f s, %.1f MB (Replay time %.0f s)"
          % (out.name, len(frames), total, out.stat().st_size / 1e6, elapsed / 1000))


def record_tour(browser, url, out, ticker):
    out.mkdir(parents=True, exist_ok=True)
    W, H = TOUR_VIEWPORT
    page = open_page(browser, url, TOUR_VIEWPORT, fake_clock=False)

    # 1. landing: the hero and the row of key numbers under it
    page.set_viewport_size({"width": W, "height": 1000})
    page.wait_for_timeout(SETTLE_MS)
    bottom = page.evaluate("Math.ceil(document.querySelector('#figures').getBoundingClientRect().bottom + scrollY)")
    png(page, out / "1-landing.png", clip={"x": 0, "y": 0, "width": W, "height": min(bottom + 28, 1000)})
    page.set_viewport_size({"width": W, "height": H})

    # 2. one claim with its badge and its source opened
    pick_company(page, ticker)
    scroll_to(page, "#debates .workspace", 156)
    page.locator("#transcript .src-btn").first.click()
    page.wait_for_timeout(SETTLE_MS)
    scroll_to(page, "#transcript .claim", 190)
    png(page, out / "2-debate.png")

    # 3. the Replay part-way, a quote just found in the filing
    page.close()
    page = open_page(browser, url, TOUR_VIEWPORT, fake_clock=True)
    start_replay(page, ticker)
    page.clock.pause_at(datetime(2026, 1, 1, 12, 0, 5))
    page.get_by_role("button", name="Watch this debate").click()
    for _ in range(200):
        page.clock.run_for(STEP_MS)
        page.wait_for_timeout(120)
        if page.evaluate(STATE_JS)["found"] >= 2:
            break
    page.clock.run_for(900)
    page.wait_for_timeout(SETTLE_MS + 200)
    png(page, out / "3-replay.png")
    page.close()

    # 4-7. the other sections, from the top of each
    page = open_page(browser, url, TOUR_VIEWPORT, fake_clock=False)
    pick_company(page, ticker)
    scroll_to(page, "#panel", 156)
    png(page, out / "4-verdict.png")
    # (name, section, extra viewport height so the whole first chart fits, wait for the chart to draw)
    for name, sel, extra, draw_ms in [("5-bias", "#bias", 0, 1200), ("6-checker", "#checker", 260, 2600), ("7-how", "#how", 0, 600)]:
        page.set_viewport_size({"width": W, "height": H + extra})
        scroll_to(page, sel, 56)
        page.wait_for_timeout(draw_ms)
        png(page, out / (name + ".png"))
    page.set_viewport_size({"width": W, "height": H})
    page.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(ROOT / "docs"), help="where to write demo.gif and tour/")
    ap.add_argument("--ticker", default="NVDA")
    ap.add_argument("--only", choices=["gif", "tour"], help="record just one of the two")
    args = ap.parse_args()
    out = Path(args.out)
    httpd, url = serve(ROOT / "site")
    try:
        with sync_playwright() as p:
            browser = launch(p)
            if args.only != "tour":
                print("walkthrough GIF")
                record_gif(browser, url, out / "demo.gif", args.ticker)
            if args.only != "gif":
                print("site tour")
                record_tour(browser, url, out / "tour", args.ticker)
            browser.close()
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
