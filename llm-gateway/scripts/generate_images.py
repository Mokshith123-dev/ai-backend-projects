"""Generate README images with Pillow (no design tools needed).

    python scripts/generate_images.py

Writes docs/images/architecture.png and docs/images/dashboard.png.
The dashboard image is a rendering of SAMPLE data, labelled as such;
the live dashboard is served by the app itself at GET /.
"""

from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "docs", "images")

BG = (15, 23, 42)        # slate-900
CARD = (30, 41, 59)      # slate-800
BORDER = (51, 65, 85)    # slate-700
TEXT = (226, 232, 240)   # slate-200
MUTED = (148, 163, 184)  # slate-400
BLUE = (56, 189, 248)
PURPLE = (167, 139, 250)
GREEN = (52, 211, 153)
AMBER = (251, 191, 36)
RED = (248, 113, 113)


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold
        else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def box(draw, xy, fill=CARD, outline=BORDER, radius=14, width=2):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def centered(draw, cx, y, text, fnt, fill=TEXT):
    draw.text((cx, y), text, font=fnt, fill=fill, anchor="ma")


def arrow(draw, start, end, fill=MUTED, width=3, label=None, label_dy=-26):
    draw.line([start, end], fill=fill, width=width)
    x, y = end
    if abs(end[0] - start[0]) >= abs(end[1] - start[1]):  # horizontal
        direction = 1 if end[0] > start[0] else -1
        draw.polygon([(x, y), (x - 12 * direction, y - 7),
                      (x - 12 * direction, y + 7)], fill=fill)
    else:  # vertical
        direction = 1 if end[1] > start[1] else -1
        draw.polygon([(x, y), (x - 7, y - 12 * direction),
                      (x + 7, y - 12 * direction)], fill=fill)
    if label:
        draw.text(((start[0] + end[0]) / 2, (start[1] + end[1]) / 2 + label_dy),
                  label, font=font(17), fill=MUTED, anchor="ma")


def architecture() -> Image.Image:
    img = Image.new("RGB", (1400, 820), BG)
    d = ImageDraw.Draw(img)
    centered(d, 700, 28, "LLM Gateway with Smart Fallbacks — Architecture",
             font(34, bold=True))
    centered(d, 700, 74, "Mock providers by default · real APIs opt-in via env vars · no paid keys required",
             font(19), MUTED)

    # Clients
    box(d, (50, 270, 270, 550))
    centered(d, 160, 292, "Client apps", font(24, bold=True))
    for i, line in enumerate(["engineering", "product", "support",
                              "", "POST /v1/chat", "team + messages",
                              "+ provider pref."]):
        centered(d, 160, 336 + i * 27, line, font(19),
                 BLUE if i < 3 else MUTED)

    # Gateway core
    box(d, (360, 150, 900, 670), outline=BLUE, width=3)
    centered(d, 630, 172, "FastAPI Gateway", font(28, bold=True))
    steps = [
        ("1  Rate limit", "token bucket per team / API key (Redis optional)"),
        ("2  Budget check", "monthly token + cost budget per team"),
        ("3  Routing + fallback", "preferred provider, then failover chain"),
        ("4  Circuit breaker", "skip failing providers during cooldown"),
        ("5  Usage logging", "tokens · estimated cost · latency"),
    ]
    for i, (title, sub) in enumerate(steps):
        y = 228 + i * 86
        box(d, (395, y, 865, y + 72), fill=(23, 32, 52))
        d.text((420, y + 10), title, font=font(22, bold=True), fill=TEXT)
        d.text((420, y + 40), sub, font=font(18), fill=MUTED)

    arrow(d, (270, 410), (360, 410), fill=BLUE)

    # Providers
    providers = [
        ("OpenAI", "mock · gpt-4o-mini", BLUE),
        ("Anthropic", "mock · claude haiku", PURPLE),
        ("Ollama (local)", "mock · llama3.1 · free", GREEN),
    ]
    for i, (name, sub, color) in enumerate(providers):
        y = 170 + i * 150
        box(d, (1010, y, 1350, y + 120), outline=color, width=3)
        centered(d, 1180, y + 22, name, font(26, bold=True))
        centered(d, 1180, y + 62, sub, font(19), MUTED)
        arrow(d, (900, y + 60), (1010, y + 60), fill=color,
              label=f"try {i + 1}" if i == 0 else f"fallback {i}")
    centered(d, 1180, 632, "failure / timeout → next provider",
             font(18), AMBER)

    # Storage + dashboard
    box(d, (360, 700, 720, 790))
    centered(d, 540, 716, "SQLite / PostgreSQL (optional)",
             font(19, bold=True))
    centered(d, 540, 748, "requests + fallback events", font(18), MUTED)
    box(d, (750, 700, 900, 790))
    centered(d, 825, 716, "Dashboard", font(19, bold=True))
    centered(d, 825, 748, "GET / · /metrics", font(18), MUTED)
    arrow(d, (540, 670), (540, 700))
    arrow(d, (825, 670), (825, 700))
    return img


def dashboard() -> Image.Image:
    img = Image.new("RGB", (1400, 900), BG)
    d = ImageDraw.Draw(img)
    d.text((40, 30), "LLM Gateway with Smart Fallbacks", font=font(34, bold=True),
           fill=TEXT)
    d.text((40, 78), "Per-team budgets · token-bucket rate limits · automatic provider failover",
           font=font(19), fill=MUTED)

    # Sample-data banner
    box(d, (40, 118, 1360, 168), fill=(113, 63, 18), outline=AMBER)
    d.text((60, 132), "SAMPLE DATA — rendering of the dashboard layout; "
                      "live numbers come from GET /metrics",
           font=font(20, bold=True), fill=(253, 230, 138))

    cards = [
        ("TOTAL REQUESTS", "128"), ("SUCCESSFUL", "124"),
        ("FALLBACKS", "9"), ("LATENCY AVG / P95", "512 / 940 ms"),
        ("TOTAL TOKENS", "184,320"), ("COST ESTIMATE", "$0.4123"),
    ]
    card_w = (1320 - 5 * 16) // 6
    for i, (label, value) in enumerate(cards):
        x = 40 + i * (card_w + 16)
        box(d, (x, 192, x + card_w, 302))
        d.text((x + 16, 210), label, font=font(15, bold=True), fill=MUTED)
        d.text((x + 16, 242), value, font=font(22 if len(value) > 8 else 27, bold=True), fill=TEXT)

    # Cost-by-team bar chart
    box(d, (40, 330, 660, 850))
    d.text((64, 352), "ESTIMATED COST BY TEAM (USD)", font=font(17, bold=True),
           fill=MUTED)
    teams = [("engineering", 0.2310, BLUE), ("product", 0.1284, PURPLE),
             ("support", 0.0529, GREEN)]
    max_cost = max(c for _, c, _ in teams)
    for i, (name, cost, color) in enumerate(teams):
        x = 120 + i * 180
        h = int((cost / max_cost) * 330)
        d.rounded_rectangle((x, 760 - h, x + 100, 760), radius=8, fill=color)
        centered(d, x + 50, 760 - h - 36, f"${cost:.4f}", font(20, bold=True))
        centered(d, x + 50, 776, name, font(19), MUTED)

    # Per-team table
    box(d, (690, 330, 1360, 580))
    d.text((714, 352), "PER-TEAM USAGE", font=font(17, bold=True), fill=MUTED)
    rows = [("Team", "Requests", "Tokens", "Cost est."),
            ("engineering", "64", "98,304", "$0.2310"),
            ("product", "41", "53,248", "$0.1284"),
            ("support", "19", "32,768", "$0.0529")]
    for r, row in enumerate(rows):
        y = 398 + r * 44
        for c, value in enumerate(row):
            d.text((714 + c * 165, y), value,
                   font=font(20, bold=(r == 0)),
                   fill=MUTED if r == 0 else TEXT)
        d.line([(714, y + 34), (1336, y + 34)], fill=BORDER, width=1)

    # Providers table
    box(d, (690, 606, 1360, 850))
    d.text((714, 628), "PROVIDERS & CIRCUIT BREAKERS", font=font(17, bold=True),
           fill=MUTED)
    rows = [("Provider", "Mode", "Requests", "Circuit"),
            ("openai", "mock", "88", "closed"),
            ("anthropic", "mock", "27", "closed"),
            ("ollama", "mock", "9", "closed")]
    for r, row in enumerate(rows):
        y = 674 + r * 44
        for c, value in enumerate(row):
            fill = MUTED if r == 0 else (GREEN if c == 3 else TEXT)
            d.text((714 + c * 165, y), value, font=font(20, bold=(r == 0)),
                   fill=fill)
        d.line([(714, y + 34), (1336, y + 34)], fill=BORDER, width=1)
    return img


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    architecture().save(os.path.join(OUT_DIR, "architecture.png"))
    dashboard().save(os.path.join(OUT_DIR, "dashboard.png"))
    print(f"Wrote {OUT_DIR}/architecture.png and dashboard.png")


if __name__ == "__main__":
    main()
