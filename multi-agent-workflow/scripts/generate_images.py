"""Generate README images with Pillow: architecture diagram + dashboard mock.

Run: python scripts/generate_images.py
The dashboard image is a labelled mock rendering with sample data (the real
dashboard is served at GET /).
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "docs" / "images"
OUT.mkdir(parents=True, exist_ok=True)

BG, CARD, INK, MUTED, ACCENT, GREEN, AMBER = (
    (15, 23, 42), (30, 41, 59), (226, 232, 240), (148, 163, 184),
    (37, 99, 235), (22, 163, 74), (217, 119, 6))


def font(size, bold=False):
    names = ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"]
    for base in ("/usr/share/fonts/truetype/dejavu/", "/usr/share/fonts/"):
        for name in names:
            p = Path(base) / name
            if p.exists():
                return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def box(d, xy, title, lines, fill=CARD, title_color=INK):
    d.rounded_rectangle(xy, radius=12, fill=fill, outline=(71, 85, 105), width=2)
    x, y = xy[0] + 16, xy[1] + 12
    d.text((x, y), title, font=font(19, bold=True), fill=title_color)
    for i, line in enumerate(lines):
        d.text((x, y + 32 + i * 22), line, font=font(15), fill=MUTED)


def arrow(d, start, end, label=""):
    d.line([start, end], fill=ACCENT, width=3)
    ex, ey = end
    d.polygon([(ex, ey), (ex - 12, ey - 6), (ex - 12, ey + 6)], fill=ACCENT)
    if label:
        d.text(((start[0] + end[0]) / 2 - 30, start[1] - 24), label,
               font=font(13), fill=MUTED)


def architecture():
    img = Image.new("RGB", (1280, 720), BG)
    d = ImageDraw.Draw(img)
    d.text((40, 28), "Multi-Agent Workflow System — Architecture", font=font(28, True), fill=INK)
    d.text((40, 68), "Deterministic agents (no API keys)  •  FastAPI  •  SQLite memory  •  job queue + retries",
           font=font(16), fill=MUTED)

    box(d, (40, 130, 300, 250), "Client / Dashboard", ["GET  /  (HTML dashboard)", "POST /workflows", "POST /workflows/{id}/approve"])
    box(d, (360, 130, 620, 250), "FastAPI app", ["app/main.py", "validation (Pydantic)", "GET /health, /docs"])
    box(d, (680, 130, 940, 250), "Job Queue + Worker", ["in-memory queue", "retries + dead-letter", "optional: Redis / Celery"])
    box(d, (980, 130, 1240, 250), "Shared Memory", ["SQLite (default)", "workflow state + messages", "optional: PostgreSQL, Chroma"])
    arrow(d, (300, 190), (355, 190)); arrow(d, (620, 190), (675, 190)); arrow(d, (940, 190), (975, 190))

    agents = [("1. Planner", ["breaks goal into steps", "detects task type"]),
              ("2. Researcher", ["tool calls: KB search,", "calculator, data lookup"]),
              ("3. Writer", ["drafts output from", "research + sources"]),
              ("4. Reviewer", ["confidence score", "escalates if unsure"])]
    for i, (title, lines) in enumerate(agents):
        x = 40 + i * 310
        box(d, (x, 330, x + 280, 460), title, lines)
        if i < 3:
            arrow(d, (x + 280, 395), (x + 305, 395))
    d.text((40, 300), "Agents (shared state passed between them):", font=font(17, True), fill=INK)

    box(d, (40, 520, 620, 650), "Human escalation", ["low confidence / sensitive task -> status = awaiting_human",
                                                       "approve endpoint resumes & completes, or rejects"],
        fill=(69, 26, 3), title_color=(253, 186, 116))
    box(d, (680, 520, 1240, 650), "Optional LLM upgrade (labelled, not required)",
        ["OpenAI / Anthropic / LangGraph behind env vars — app/llm.py",
         "swap a template step for a model call, same interfaces"])
    arrow(d, (1090, 460), (330, 515), "escalate if unsure")
    img.save(OUT / "architecture.png")


def dashboard():
    img = Image.new("RGB", (1280, 760), BG)
    d = ImageDraw.Draw(img)
    d.text((40, 28), "Multi-Agent Workflow System", font=font(28, True), fill=INK)
    d.text((40, 68), "Planner -> Researcher (tools) -> Writer -> Reviewer -> Human escalation   •   SAMPLE DATA",
           font=font(15), fill=MUTED)

    box(d, (40, 110, 620, 330), "New workflow", ["Goal: Write a research report on", "multi-agent systems and RAG", "", "[ Run workflow ]"])
    box(d, (660, 110, 1240, 330), "Workflows (sample)", [
        "Research report on RAG        completed  conf 0.90",
        "Ticket: production API down   completed  conf 0.80",
        "Sales data summary            completed  conf 0.95",
        "Refund + delete account       awaiting_human  conf 0.40"])
    box(d, (40, 360, 620, 540), "Escalation queue (awaiting human)", [
        "Approve a refund payment and delete", "the customer account permanently",
        "Reason: sensitive action detected", "[ Approve ]   [ Reject ]"],
        fill=(69, 26, 3), title_color=(253, 186, 116))
    box(d, (660, 360, 1240, 720), "Agent timeline (sample)", [
        "Planner: Plan created (research_report)",
        "Researcher: Called 1 tool; found 3 sources",
        "Writer: Draft written from 3 source(s)",
        "Reviewer: Confidence 0.90 — approved",
        "", "Steps: 1 Search KB  2 Draft report  3 Review"])
    d.text((40, 575), "Dashboard mock rendered with Pillow from sample data —", font=font(14), fill=MUTED)
    d.text((40, 598), "run the app and open GET / for the live dashboard.", font=font(14), fill=MUTED)
    img.save(OUT / "dashboard.png")


if __name__ == "__main__":
    architecture()
    dashboard()
    print(f"Wrote {OUT}/architecture.png and {OUT}/dashboard.png")
