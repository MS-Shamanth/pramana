# ruff: noqa: E501  (slide layout: one shape per line reads better than wrapped calls)
"""Build the SNH'26 submission deck (docs/deck/Pramana-SNH26.pptx) in the official PPT format.

    python scripts/build_deck.py [--project-id ID] [--video URL]

Needs python-pptx, Pillow and qrcode, which are not project dependencies (run it from a separate
environment: `uv venv %USERPROFILE%\\deckenv`, then `uv pip install --python ... python-pptx
qrcode`). Icons are Segoe Fluent Icons glyphs rendered to PNG, so the deck needs no icon font.

Visual system: charcoal background with a faint dot grid; colour only where it means something
(mint for observed, amber for inferred, slate for remembered, grey for unknown, red for failure);
benchmark wins are shown with a highlighted cell, never with green. Every number on the slides
comes from docs/results/ and docs/PROGRESS.md.
"""

from __future__ import annotations

import argparse
import math
import tempfile
from pathlib import Path

from lxml import etree
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "deck" / "Pramana-SNH26.pptx"
SHOTS = ROOT / "docs" / "screenshots"
REPO = "https://github.com/MS-Shamanth/pramana"

BG, CARD, RAISED, LIFT = "101214", "16181B", "1E2124", "25292D"
LINE, LINE2 = "2A2D31", "3A3E43"
TEXT, TEXT2, TEXT3 = "F2F1EE", "A9ABAF", "7E8186"
OBS, INF, REM, UNK, FAIL = "4BC99A", "D7AA50", "9AA3C7", "77797E", "E5484D"
SANS, SEMI, MONO = "Segoe UI", "Segoe UI Semibold", "Consolas"

W, H = 13.333, 7.5
MX = 0.6
TOP = 1.95  # where content starts under the title block

ICONS = {
    "camera": "E722", "mic": "E720", "phone": "E8EA", "laptop": "E7F8", "keyboard": "E765",
    "chat": "E8BD", "walk": "E805", "layers": "E81E", "pulse": "E9D9", "chart": "E9D2",
    "speed": "EC4A", "stopwatch": "E916", "gear": "E713", "warning": "E7BA", "chip": "E950",
    "gpu": "E964", "cloud": "E753", "link": "E71B", "database": "EE94", "checklist": "E9D5",
    "devices": "E772", "shield": "E7EF", "play": "E768", "video": "E714", "history": "E81C",
    "nodes": "EC26", "robot": "E99A", "sliders": "E9E9", "heart": "EB51", "sync": "E895",
    "check": "E8FB", "percent": "E94C", "dashboard": "E8A1", "eye": "E890", "sketch": "ED62",
    "search": "F6FA", "people": "E716", "bars": "F404", "bolt": "E945",
}  # fmt: skip


def rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h)


# ----- generated images ----------------------------------------------------------------------
class Assets:
    def __init__(self) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="pramana-deck-"))
        self.font = ImageFont.truetype(r"C:\Windows\Fonts\SegoeIcons.ttf", 200)
        self._icons: dict[tuple[str, str], Path] = {}
        self.background = self._background()
        self.glow = self._glow(OBS)

    def icon(self, name: str, color: str = OBS) -> Path:
        key = (name, color)
        if key not in self._icons:
            img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            glyph = chr(int(ICONS[name], 16))
            x0, y0, x1, y1 = d.textbbox((0, 0), glyph, font=self.font)
            d.text(((256 - (x1 - x0)) / 2 - x0, (256 - (y1 - y0)) / 2 - y0), glyph,
                   font=self.font, fill="#" + color)  # fmt: skip
            path = self.dir / f"icon-{name}-{color}.png"
            img.save(path)
            self._icons[key] = path
        return self._icons[key]

    def _background(self) -> Path:
        s = 2  # draw at twice the size, then scale down for smooth dots
        img = Image.new("RGB", (1920 * s, 1080 * s), "#" + BG)
        d = ImageDraw.Draw(img)
        step = 26 * s
        for y in range(step // 2, 1080 * s, step):
            for x in range(step // 2, 1920 * s, step):
                d.ellipse((x - 1.6 * s, y - 1.6 * s, x + 1.6 * s, y + 1.6 * s), fill="#1B1E22")
        img = img.resize((1920, 1080), Image.LANCZOS)
        # a soft vignette, so the centre reads a little lighter than the edges
        shade = Image.new("L", (1920, 1080), 0)
        sd = ImageDraw.Draw(shade)
        sd.ellipse((-400, -500, 2320, 1580), fill=255)
        shade = shade.filter(ImageFilter.GaussianBlur(220))
        dark = Image.new("RGB", (1920, 1080), "#0B0C0E")
        img = Image.composite(img, dark, shade)
        path = self.dir / "background.png"
        img.save(path)
        return path

    def _glow(self, color: str) -> Path:
        img = Image.new("RGBA", (800, 800), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        r, g, b = (int(color[i : i + 2], 16) for i in (0, 2, 4))
        d.ellipse((250, 250, 550, 550), fill=(r, g, b, 120))
        img = img.filter(ImageFilter.GaussianBlur(90))
        path = self.dir / f"glow-{color}.png"
        img.save(path)
        return path

    def qr(self, url: str) -> Path:
        import qrcode

        img = qrcode.make(url, border=1, box_size=12).convert("RGB")
        path = self.dir / "qr.png"
        img.save(path)
        return path


A: Assets


# ----- primitives ------------------------------------------------------------------------------
def rect(slide, x, y, w, h, fill=None, line=None, r=0.12, lw=0.75, dash=None, shape=None):
    kind = shape or (MSO_SHAPE.ROUNDED_RECTANGLE if r else MSO_SHAPE.RECTANGLE)
    s = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    if kind == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = min(0.5, r / min(w, h))
    if fill:
        s.fill.solid()
        s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(lw)
        if dash:
            s.line.dash_style = dash
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    s.text_frame.text = ""
    return s


def oval(slide, cx, cy, d, fill=None, line=None, lw=1.25, dash=None):
    return rect(slide, cx - d / 2, cy - d / 2, d, d, fill, line, r=0, lw=lw, dash=dash,
                shape=MSO_SHAPE.OVAL)  # fmt: skip


def mark(slide, cx, cy, status, d=0.17):
    """The dashboard's status marks: solid, dashed ring, dotted ring, plain ring."""
    if status == "observed":
        oval(slide, cx, cy, d, fill=OBS)
    elif status == "inferred":
        oval(slide, cx, cy, d, line=INF, lw=1.5, dash=MSO_LINE_DASH_STYLE.DASH)
    elif status == "remembered":
        oval(slide, cx, cy, d, line=REM, lw=1.75, dash=MSO_LINE_DASH_STYLE.ROUND_DOT)
    else:
        oval(slide, cx, cy, d, line=UNK, lw=1.0)


def logo(slide, x, y, d=0.36, color=TEXT):
    oval(slide, x + d / 2, y + d / 2, d, line=color, lw=1.5, dash=MSO_LINE_DASH_STYLE.DASH)
    oval(slide, x + d / 2, y + d / 2, d * 0.36, fill=color)


def line(slide, x1, y1, x2, y2, color=LINE, lw=0.75, arrow=False, dash=None):
    c = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2)
    )
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(lw)
    if dash:
        c.line.dash_style = dash
    if arrow:
        ln = c.line._get_or_add_ln()
        tail = etree.SubElement(ln, qn("a:tailEnd"))
        tail.set("type", "triangle")
        tail.set("w", "med")
        tail.set("len", "med")
    return c


def text(slide, x, y, w, h, paras, size=14, color=TEXT, font=SANS, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, space=4, spacing=1.12, bold=False):  # fmt: skip
    """``paras``: a string, or a list of paragraphs; a paragraph is a string or a list of
    (text, overrides) segments, where overrides may set size, color, font and bold."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Emu(0)
    tf.vertical_anchor = anchor
    if isinstance(paras, str):
        paras = [paras]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space)
        p.line_spacing = spacing
        segments = [(para, {})] if isinstance(para, str) else para
        for seg, style in segments:
            run = p.add_run()
            run.text = seg
            f = run.font
            f.name = style.get("font", font)
            f.size = Pt(style.get("size", size))
            f.bold = style.get("bold", bold)
            f.color.rgb = rgb(style.get("color", color))
    return tb


def icon(slide, name, x, y, size=0.34, color=OBS):
    slide.shapes.add_picture(
        str(A.icon(name, color)), Inches(x), Inches(y), Inches(size), Inches(size)
    )


def icon_tile(slide, name, x, y, size=0.56, color=OBS):
    """An icon on a small raised square, as in the reference slide."""
    rect(slide, x, y, size, size, fill=RAISED, line=LINE2, r=0.1)
    pad = size * 0.22
    icon(slide, name, x + pad, y + pad, size - 2 * pad, color)


def card(slide, x, y, w, h, fill=CARD, border=LINE, lw=0.75):
    return rect(slide, x, y, w, h, fill=fill, line=border, r=0.14, lw=lw)


def heading(slide, x, y, w, title, ic=None, note=None, size=15, color=TEXT, icolor=OBS):
    tx = x
    if ic:
        icon(slide, ic, x, y + 0.01, 0.28, icolor)
        tx = x + 0.4
    segs = [(title, {"bold": True, "size": size, "color": color})]
    if note:
        segs.append((f"   {note}", {"size": 11, "color": TEXT3}))
    text(slide, tx, y, w - (tx - x), 0.4, [segs])


def picture(slide, path, x, y, w, crop=(0, 0, 0, 0), border=True):
    pic = slide.shapes.add_picture(str(path), Inches(x), Inches(y), width=Inches(w))
    left, top, right, bottom = crop
    pic.crop_left, pic.crop_top, pic.crop_right, pic.crop_bottom = left, top, right, bottom
    full_w, full_h = pic.image.size
    vis_w, vis_h = full_w * (1 - left - right), full_h * (1 - top - bottom)
    pic.width = Inches(w)
    pic.height = Inches(w * vis_h / vis_w)
    if border:
        pic.line.color.rgb = rgb(LINE2)
        pic.line.width = Pt(0.75)
    return pic, w * vis_h / vis_w


def numbered(slide, cx, cy, n, d=0.34, fill=TEXT, color=BG):
    oval(slide, cx, cy, d, fill=fill)
    text(slide, cx - d / 2, cy - d / 2, d, d, str(n), size=12, color=color, bold=True,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)  # fmt: skip


def checklist_tag(slide, x, y, n, name, w=4.0):
    """The AI checklist item, named exactly as in the official format."""
    rect(slide, x, y, 1.55, 0.3, fill=LIFT, line=LINE2, r=0.08)
    text(slide, x, y, 1.55, 0.3, f"Checklist item {n}", size=10, color=TEXT2, font=MONO,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)  # fmt: skip
    text(slide, x + 1.7, y - 0.04, w - 1.7, 0.4, name, size=16, bold=True)


# ----- slide frame -----------------------------------------------------------------------------
class Deck:
    def __init__(self) -> None:
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Inches(W), Inches(H)
        self.slides: list = []

    def new(self, section: str, title: str | None = None, sub: str | None = None):
        s = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = rgb(BG)
        s.shapes.add_picture(str(A.background), 0, 0, Inches(W), Inches(H))
        # header: section label, a hairline, the logo on the right
        text(s, MX, 0.33, 4.5, 0.25, section, size=11, color=TEXT3, font=MONO)
        lx = MX + 0.095 * len(section) + 0.35
        line(s, lx, 0.45, W - MX - 1.75, 0.45, color=LINE2)
        logo(s, W - MX - 1.42, 0.31, d=0.28)
        text(s, W - MX - 1.04, 0.3, 1.1, 0.3, "Pramana", size=14, bold=True)
        if title:
            text(s, MX, 0.66, W - 2 * MX, 0.7, title, size=31, bold=True)
        if sub:
            rect(s, MX, 1.43, 0.05, 0.3, fill=INF, r=0)
            text(s, MX + 0.2, 1.4, W - 2 * MX - 0.2, 0.4, sub, size=14.5, color=TEXT2)
        self.slides.append(s)
        return s

    def number_pages(self) -> None:
        n = len(self.slides)
        for i, s in enumerate(self.slides, 1):
            text(s, W - MX - 1.5, 7.12, 1.5, 0.22, f"{i:02d} / {n:02d}", size=9, color=TEXT3,
                 font=MONO, align=PP_ALIGN.RIGHT)  # fmt: skip
            text(s, MX, 7.12, 6, 0.22, "Pramana  ·  SNH'26  ·  AI track  ·  MS Shamanth",
                 size=9, color=TEXT3, font=MONO)  # fmt: skip


STATUS = [
    ("observed", "Observed", "pratyaksha", "A healthy sensor sees it right now", OBS),
    ("inferred", "Inferred", "anumana", "Worked out from the other sensors", INF),
    ("remembered", "Remembered", "smriti", "Last known, fading at the pace it changes", REM),
    ("unknown", "Unknown", "no valid source", "Not enough evidence, so it says so", UNK),
]


# ----- 01 ------------------------------------------------------------------------------------------
def s_cover(d: Deck, project_id: str | None):
    s = d.new("01  Basic information")
    # the logo, large, in the four line styles, with a soft glow
    cx, cy = 10.55, 3.0
    s.shapes.add_picture(str(A.glow), Inches(cx - 2.2), Inches(cy - 2.2), Inches(4.4), Inches(4.4))
    oval(s, cx, cy, 3.9, line=LINE2, lw=1.0)
    oval(s, cx, cy, 3.05, line=REM, lw=1.75, dash=MSO_LINE_DASH_STYLE.ROUND_DOT)
    oval(s, cx, cy, 2.2, line=INF, lw=2.0, dash=MSO_LINE_DASH_STYLE.DASH)
    oval(s, cx, cy, 0.85, fill=OBS)
    for label, color, dy in (
        ("remembered", REM, -1.52),
        ("inferred", INF, -1.1),
        ("observed", OBS, 0.55),
    ):
        lw_ = 0.085 * len(label) + 0.2
        rect(s, cx - lw_ / 2, cy + dy - 0.12, lw_, 0.26, fill=BG, r=0.06)
        text(
            s,
            cx - 1.0,
            cy + dy - 0.1,
            2.0,
            0.25,
            label,
            size=9,
            color=color,
            font=MONO,
            align=PP_ALIGN.CENTER,
        )

    logo(s, MX, 1.05, d=0.46)
    text(s, MX + 0.62, 1.06, 4, 0.5, "Pramana", size=22, bold=True)
    text(
        s,
        MX,
        1.72,
        8.2,
        1.7,
        ["AI that knows", "how it knows"],
        size=50,
        bold=True,
        space=0,
        spacing=0.98,
    )
    text(s, MX, 3.55, 7.4, 0.8, "A multimodal AI that keeps working when a sensor fails, and labels every fact by how it knows it.",
         size=16, color=TEXT2, spacing=1.15)  # fmt: skip

    # the four ways of knowing: the idea the whole project rests on
    tw, gap = 1.98, 0.13
    for i, (status, name, word, meaning, color) in enumerate(STATUS):
        x = MX + i * (tw + gap)
        card(s, x, 4.42, tw, 1.42)
        rect(s, x + 0.2, 4.42, 0.6, 0.04, fill=color, r=0)
        mark(s, x + 0.32, 4.78, status, d=0.2)
        text(s, x + 0.55, 4.64, tw - 0.6, 0.3, name, size=14, bold=True)
        text(s, x + 0.2, 4.98, tw - 0.35, 0.25, word, size=10, color=color, font=MONO)
        text(s, x + 0.2, 5.25, tw - 0.35, 0.6, meaning, size=10.5, color=TEXT2, spacing=1.05)

    # slim metadata strip
    cells = [("Full name", "MS Shamanth"), ("Track", "AI")]
    if project_id:
        cells.append(("Project ID", project_id))
    cells += [("Project title", "Pramana"), ("Problem statement", "SNH-AI-04 SenseFusion")]
    card(s, MX, 6.12, W - 2 * MX, 0.78)
    cw = (W - 2 * MX) / len(cells)
    for i, (label, value) in enumerate(cells):
        x = MX + i * cw
        if i:
            line(s, x, 6.27, x, 6.75, color=LINE2)
        text(s, x + 0.25, 6.22, cw - 0.4, 0.22, label, size=10, color=TEXT3)
        text(s, x + 0.25, 6.45, cw - 0.4, 0.35, value, size=14, bold=True)


# ----- 02 ------------------------------------------------------------------------------------------
def s_problem(d: Deck):
    s = d.new("02  Problem & context", "Sensors fail. Most systems keep reporting as if they hadn't.",
              "Mapped challenge: SNH-AI-04 SenseFusion, AI for Missing-Sensor Intelligence")  # fmt: skip
    # the problem as a picture: the same moment, two systems
    cw = 7.55
    card(s, MX, TOP, cw, 3.05)
    heading(
        s,
        MX + 0.3,
        TOP + 0.22,
        cw - 0.6,
        "The camera is covered, then you walk away",
        "camera",
        icolor=FAIL,
    )
    sx = MX + 0.3
    for i, (ic, name, ok) in enumerate(
        (
            ("camera", "Camera  failed", False),
            ("mic", "Microphone  OK", True),
            ("phone", "Phone  OK", True),
        )
    ):
        x = sx + i * 2.3
        icon(s, ic, x, TOP + 0.72, 0.24, OBS if ok else FAIL)
        text(s, x + 0.33, TOP + 0.72, 1.9, 0.3, name, size=11.5, color=TEXT2 if ok else FAIL)
    half = (cw - 0.75) / 2
    for j, (who, value, how, verdict, good) in enumerate((
        ("A typical fusion system", "At the desk  ·  100%", "the camera's last frame, shown as if current", "Wrong, and nothing says so", False),
        ("Pramana", "Away from the desk  ·  98%", "inferred from the phone's walking rhythm; visual confirmation unavailable", "Right, and labelled as a guess", True),
    )):  # fmt: skip
        x = MX + 0.3 + j * (half + 0.15)
        y = TOP + 1.18
        rect(s, x, y, half, 1.62, fill=RAISED, line=LINE2, r=0.1)
        text(s, x + 0.22, y + 0.14, half - 0.4, 0.25, who, size=10.5, color=TEXT3)
        if good:
            rect(s, x + 0.22, y + 0.46, 0.04, 0.62, fill=INF, r=0)
        else:
            rect(s, x + 0.22, y + 0.46, 0.04, 0.62, fill=OBS, r=0)
        text(s, x + 0.38, y + 0.42, half - 0.55, 0.35, value, size=15, bold=True)
        text(s, x + 0.38, y + 0.76, half - 0.55, 0.45, how, size=10.5, color=TEXT2, spacing=1.05)
        icon(s, "check" if good else "warning", x + 0.22, y + 1.24, 0.22, TEXT if good else FAIL)
        text(
            s,
            x + 0.52,
            y + 1.22,
            half - 0.7,
            0.3,
            verdict,
            size=11.5,
            bold=True,
            color=TEXT if good else FAIL,
        )

    # who needs it
    rx = MX + cw + 0.3
    rw = W - MX - rx
    heading(s, rx, TOP + 0.02, rw, "Target users")
    users = [
        ("dashboard", "Smart offices", "presence, focus and meeting state"),
        ("heart", "Assistive and elder care", "a blocked camera must not read as all fine"),
        ("robot", "Robots, kiosks, edge devices", "cheap sensors that fail often"),
        ("nodes", "AI agent builders", "read Pramana's facts over MCP"),
    ]
    for i, (ic, name, why) in enumerate(users):
        y = TOP + 0.5 + i * 0.64
        icon_tile(s, ic, rx, y, 0.5)
        text(s, rx + 0.65, y + 0.0, rw - 0.65, 0.3, name, size=13, bold=True)
        text(s, rx + 0.65, y + 0.27, rw - 0.65, 0.3, why, size=11, color=TEXT2)

    # why it matters
    y = TOP + 3.28
    card(s, MX, y, W - 2 * MX, 1.42)
    heading(s, MX + 0.3, y + 0.2, 3, "Why it matters")
    points = [
        (
            "Failures are routine",
            "A lens gets covered, a room goes dark, a microphone is muted, a phone disconnects.",
        ),
        (
            "Silent failure is the danger",
            "Keeping the last reading as if current puts stale data behind decisions.",
        ),
        (
            "Trust needs provenance",
            "Care, safety and automation must know what was seen and what was guessed.",
        ),
    ]
    pw = (W - 2 * MX - 0.6) / 3
    for i, (head, body) in enumerate(points):
        x = MX + 0.3 + i * pw
        text(s, x, y + 0.58, pw - 0.3, 0.75, [[(head, {"bold": True, "color": TEXT}), ("   " + body, {})]],
             size=11.5, color=TEXT2, spacing=1.1)  # fmt: skip


def s_challenge(d: Deck):
    s = d.new("02  Problem & context", "Six required capabilities, each met by a specific part",
              "From the SNH-AI-04 problem statement. The R-numbers are used across the deck.")  # fmt: skip
    tiles = [
        ("R1", "pulse", "Detect missing or degraded inputs", "Health checks on every stream: blocked, dark, frozen, blurred, noisy, silent, clipped, disconnected, delayed, each with a reason.", "a blacked-out camera is caught in 0.2 s"),
        ("R2", "sliders", "Estimate reliability of the rest", "Each sensor's evidence counts by its health (OK 1, degraded 0.5, failed 0) times trust, rebuilt over 2 s after a recovery.", "shown live as a % per sensor"),
        ("R3", "sketch", "Temporary representation of the gap", "Inferred and remembered facts keep the picture going; the camera panel sketches what Pramana believes, labelled as not an image.", "\"away from the desk\", from the phone"),
        ("R4", "percent", "Quantify uncertainty", "A probability and an interval on every fact, calibrated and checked on held-out sessions.", "calibration error 0.008"),
        ("R5", "shield", "Never present inference as observation", "A fact is observed only while a healthy sensor that measures it directly supports it.", "0 violations in every test condition"),
        ("R6", "sync", "Recalibrate when the sensor returns", "The returning sensor grades what was believed during the outage; trust ramps back in 2 s.", "scored against the last reading"),
    ]  # fmt: skip
    tw, th, gx, gy = (W - 2 * MX - 0.4) / 3, 2.33, 0.2, 0.2
    for i, (rid, ic, need, how, proof) in enumerate(tiles):
        x = MX + (i % 3) * (tw + gx)
        y = TOP + (i // 3) * (th + gy)
        card(s, x, y, tw, th)
        icon_tile(s, ic, x + 0.25, y + 0.25, 0.52)
        text(s, x + 0.92, y + 0.25, 1, 0.3, rid, size=12, color=TEXT3, font=MONO)
        text(s, x + 0.92, y + 0.46, tw - 1.1, 0.6, need, size=13.5, bold=True, spacing=0.98)
        text(s, x + 0.25, y + 1.12, tw - 0.5, 0.8, how, size=11, color=TEXT2, spacing=1.06)
        line(s, x + 0.25, y + th - 0.48, x + tw - 0.25, y + th - 0.48, color=LINE)
        text(s, x + 0.25, y + th - 0.38, tw - 0.5, 0.3, proof, size=10.5, color=TEXT, font=MONO)


# ----- 03 ------------------------------------------------------------------------------------------
def s_architecture(d: Deck):
    s = d.new("03  Solution overview", "Architecture: each sensor brings its own evidence",
              "Five stages on one laptop. Only a spoken answer's text leaves it, to ElevenLabs.")  # fmt: skip
    stages = [
        ("devices", "Sense", "three everyday sensors", ["Webcam, 15 fps", "Microphone, 16 kHz", "Phone motion, 60 Hz"]),
        ("eye", "Perceive", "models turn signals into features", ["YOLO26 pose + tracking", "AST sound classes", "Motion features"]),
        ("pulse", "Health", "can each stream be trusted?", ["OK · degraded · failed", "15 failure kinds", "Failure injector"]),
        ("nodes", "Fuse", "combine whatever works", ["Evidence per sensor", "× health × trust", "Fading Markov memory"]),
    ]  # fmt: skip
    sw, gap, sh = 2.2, 0.36, 2.85
    x = MX
    for i, (ic, name, line1, items) in enumerate(stages):
        card(s, x, TOP, sw, sh)
        icon_tile(s, ic, x + 0.22, TOP + 0.22, 0.52)
        text(s, x + 0.86, TOP + 0.22, 0.5, 0.25, f"{i + 1}", size=11, color=TEXT3, font=MONO)
        text(s, x + 0.86, TOP + 0.44, sw - 0.95, 0.35, name, size=15, bold=True)
        text(s, x + 0.22, TOP + 0.92, sw - 0.4, 0.45, line1, size=11, color=TEXT2)
        for k, item in enumerate(items):
            yy = TOP + 1.45 + k * 0.42
            line(s, x + 0.22, yy - 0.06, x + sw - 0.22, yy - 0.06, color=LINE)
            text(s, x + 0.22, yy, sw - 0.4, 0.35, item, size=11, color=TEXT)
        line(
            s,
            x + sw + 0.06,
            TOP + sh / 2,
            x + sw + gap - 0.06,
            TOP + sh / 2,
            color=TEXT2,
            lw=2.0,
            arrow=True,
        )
        x += sw + gap

    # the facts: the part that makes Pramana different, emphasised
    fw = W - MX - x
    s.shapes.add_picture(
        str(A.glow), Inches(x - 0.6), Inches(TOP - 0.6), Inches(fw + 1.2), Inches(sh + 1.2)
    )
    rect(s, x, TOP, fw, sh, fill=CARD, line=OBS, r=0.14, lw=1.25)
    icon_tile(s, "checklist", x + 0.22, TOP + 0.22, 0.52)
    text(s, x + 0.86, TOP + 0.22, 0.5, 0.25, "5", size=11, color=TEXT3, font=MONO)
    text(s, x + 0.86, TOP + 0.44, fw - 0.95, 0.35, "Facts", size=15, bold=True)
    text(
        s,
        x + 0.22,
        TOP + 0.92,
        fw - 0.4,
        0.45,
        "value, probability, interval, evidence",
        size=11,
        color=TEXT2,
    )
    for k, (status, name, *_rest) in enumerate(STATUS):
        yy = TOP + 1.42 + k * 0.33
        mark(s, x + 0.34, yy + 0.12, status)
        text(s, x + 0.58, yy, fw - 0.7, 0.3, name, size=12)

    # recovery loop
    text(s, MX, TOP + sh + 0.16, W - 2 * MX, 0.3,
         [[("↺  ", {"color": OBS, "size": 13}), ("When a failed sensor returns, it grades what Pramana believed during the outage (R6), and its trust ramps back in 2 s.", {})]],
         size=12, color=TEXT2)  # fmt: skip

    # supporting layer
    y = TOP + sh + 0.68
    line(s, x + fw / 2, TOP + sh, x + fw / 2, y - 0.04, color=TEXT2, lw=1.5, arrow=True)
    card(s, MX, y, W - 2 * MX, 1.35)
    text(s, MX + 0.25, y + 0.18, 2.0, 0.3, "Built on the facts", size=11, color=TEXT3)
    outs = [
        ("dashboard", "Dashboard", "ledger, history, sketch"),
        ("chat", "Ask Pramana", "Whisper → Gemma → checker"),
        ("link", "MCP server", "5 read-only tools for AI agents"),
        ("history", "Record & replay", "exact replay, training, evaluation"),
    ]
    ow = (W - 2 * MX - 0.5) / 4
    for i, (ic, name, note) in enumerate(outs):
        ox = MX + 0.25 + i * ow
        icon_tile(s, ic, ox, y + 0.5, 0.5)
        text(s, ox + 0.65, y + 0.5, ow - 0.75, 0.3, name, size=13, bold=True)
        text(s, ox + 0.65, y + 0.78, ow - 0.75, 0.3, note, size=10.5, color=TEXT2)


def s_built(d: Deck):
    s = d.new("03  Solution overview", "What was built in four days",
              "1 to 4 December 2026  ·  57 automated tests  ·  3 recorded sessions  ·  tags v0.25 → v1.0")  # fmt: skip
    pw = 7.0
    px = W - MX - pw
    _, ph = picture(
        s, SHOTS / "replay-2-left-while-camera-off.png", px, TOP, pw, crop=(0.0, 0.0, 0.0, 0.4)
    )
    text(s, px, TOP + ph + 0.1, pw, 0.3,
         "Camera failed, user gone: Pramana infers \"away from the desk\" from the phone. Demo replay, synthetic inputs.",
         size=10, color=TEXT3)  # fmt: skip

    lw = px - MX - 0.3
    parts = [
        ("devices", "Sensing and perception", "Webcam, microphone and a phone streaming over local HTTPS from a QR code. YOLO26 pose and AST sounds on the GPU. 15 failure kinds detected."),
        ("nodes", "Evidence and reasoning engine", "Six facts, four ways of knowing, calibrated probabilities. Trained and tested on recorded sessions against three baselines."),
        ("dashboard", "Dashboard, voice and agents", "Fact ledger and history, camera sketch, recovery scoreboard. Spoken questions with a claim checker, an MCP server, and a replay that needs no sensors."),
    ]  # fmt: skip
    for i, (ic, head, body) in enumerate(parts):
        y = TOP + i * 1.47
        card(s, MX, y, lw, 1.37)
        icon_tile(s, ic, MX + 0.2, y + 0.2, 0.5)
        text(s, MX + 0.82, y + 0.18, lw - 0.95, 0.3, f"{i + 1}", size=10, color=TEXT3, font=MONO)
        text(s, MX + 0.82, y + 0.37, lw - 0.95, 0.35, head, size=13.5, bold=True)
        text(s, MX + 0.2, y + 0.76, lw - 0.4, 0.58, body, size=10, color=TEXT2, spacing=1.02)

    # technologies, grouped, and the numbers that show the work
    y = 6.43
    groups = [("Perception", "YOLO26 · AST · OpenCV"), ("Reasoning", "NumPy · scikit-learn"),
              ("Language and voice", "Gemma 4 · Whisper · ElevenLabs"),
              ("App", "FastAPI · React · TypeScript · MCP")]  # fmt: skip
    gw = (W - 2 * MX) / 4
    for i, (g, items) in enumerate(groups):
        x = MX + i * gw
        if i:
            line(s, x - 0.1, y + 0.02, x - 0.1, y + 0.55, color=LINE2)
        text(s, x, y, gw - 0.2, 0.25, g, size=10, color=TEXT3)
        text(s, x, y + 0.25, gw - 0.2, 0.3, items, size=11, color=TEXT)


# ----- 04 ------------------------------------------------------------------------------------------
def s_ai(d: Deck):
    s = d.new("04  AI track", "AI approach: fusion that weighs its own evidence",
              "Computer vision · audio events · speech in and out · probabilistic fusion · an LLM agent with a guardrail")  # fmt: skip
    groups = [
        ("Perception", [
            ("walk", "Pose and people", "YOLO26n-pose + ByteTrack", "person at the desk, facing, hands at keyboard height, movement, a second person"),
            ("pulse", "Sound events", "AST, AudioSet 527 classes", "speech, typing, footsteps, door and knock"),
            ("phone", "Phone motion", "signal features + rules", "still, moving or walking, and whether the phone is carried"),
        ]),
        ("Reasoning", [
            ("nodes", "Scene engine", "per-sensor evidence + HMM", "fuses whatever works, weighted by health and trust; labels each fact's status"),
        ]),
        ("Agent", [
            ("chat", "Ask Pramana", "Whisper small.en → Gemma 4 E2B", "answers from the facts only; a checker blocks claims no healthy sensor supports"),
            ("mic", "Voice", "ElevenLabs eleven_flash_v2_5", "speaks the answer; the browser's voice without a key"),
        ]),
    ]  # fmt: skip
    y = TOP
    rh = 0.56
    for gname, rows in groups:
        gh = len(rows) * rh + 0.1
        card(s, MX, y, W - 2 * MX, gh)
        text(
            s,
            MX + 0.25,
            y + 0.05,
            1.3,
            gh - 0.1,
            gname,
            size=12,
            color=TEXT3,
            anchor=MSO_ANCHOR.MIDDLE,
        )
        line(s, MX + 1.55, y + 0.12, MX + 1.55, y + gh - 0.12, color=LINE2)
        for k, (ic, comp, model, out) in enumerate(rows):
            ry = y + 0.05 + k * rh
            if k:
                line(s, MX + 1.75, ry, W - MX - 0.25, ry, color=LINE)
            icon(s, ic, MX + 1.78, ry + 0.14, 0.28)
            text(s, MX + 2.2, ry + 0.13, 2.0, 0.35, comp, size=13, bold=True)
            rect(s, MX + 4.15, ry + 0.11, 3.0, 0.34, fill=RAISED, line=LINE2, r=0.08)
            text(
                s,
                MX + 4.15,
                ry + 0.11,
                3.0,
                0.34,
                model,
                size=10.5,
                font=MONO,
                color=TEXT,
                align=PP_ALIGN.CENTER,
                anchor=MSO_ANCHOR.MIDDLE,
            )
            text(
                s,
                MX + 7.35,
                ry + 0.08,
                W - MX - (MX + 7.35) - 0.25,
                0.48,
                out,
                size=11,
                color=TEXT2,
                spacing=1.0,
                anchor=MSO_ANCHOR.MIDDLE,
            )
        y += gh + 0.14

    # the idea, as a closing statement
    rect(s, MX, y + 0.12, 0.05, 0.75, fill=INF, r=0)
    text(s, MX + 0.22, y + 0.08, W - 2 * MX - 0.3, 0.85,
         [[("Each sensor brings its own evidence, so any subset still works. ", {"bold": True, "color": TEXT}),
           ("A fact counts as observed only while a healthy sensor that measures it directly supports it; everything else is inferred, remembered or unknown.", {})]],
         size=15.5, color=TEXT2, spacing=1.12)  # fmt: skip


# ----- 05 ------------------------------------------------------------------------------------------
def s_impact(d: Deck):
    s = d.new("05  Impact & demo summary", "Keeps working when a sensor fails, and says how it knows",
              "Expected impact for anyone who acts on what a multimodal AI reports.")  # fmt: skip
    metrics = [
        ("camera", "0.95", "typing tracked with the camera failed; the best baseline manages 0.86"),
        (
            "shield",
            "0",
            "facts shown as observed without a healthy sensor, in every test condition",
        ),
        ("cloud", "Offline", "runs on one laptop; no camera images or audio leave it"),
        ("link", "MCP", "other AI agents read the same facts through 5 read-only tools"),
    ]
    mw = (W - 2 * MX - 0.45) / 4
    for i, (ic, big, small) in enumerate(metrics):
        x = MX + i * (mw + 0.15)
        card(s, x, TOP, mw, 1.62)
        icon(s, ic, x + 0.25, TOP + 0.25, 0.3)
        text(s, x + 0.25, TOP + 0.6, mw - 0.4, 0.5, big, size=28, bold=True)
        text(s, x + 0.25, TOP + 1.1, mw - 0.4, 0.5, small, size=10.5, color=TEXT2, spacing=1.05)

    y = TOP + 1.85
    text(s, MX, y, 6, 0.35, [[("Key differentiators", {"bold": True, "size": 15})]])
    diffs = [
        ("layers", "Four ways of knowing", "Every fact is observed, inferred, remembered or unknown (pratyaksha, anumana, smriti), never just a number."),
        ("sync", "It grades itself", "When a sensor returns, its guesses during the outage are scored, and so is simply keeping the last reading."),
        ("history", "It shows its working", "Each fact's history: the evidence for and against, and the cause of every change."),
        ("chat", "An honest voice", "Spoken answers are checked against the facts; a claim no healthy sensor supports is blocked."),
    ]  # fmt: skip
    dw = (W - 2 * MX - 0.2) / 2
    for i, (ic, head, body) in enumerate(diffs):
        x = MX + (i % 2) * (dw + 0.2)
        yy = y + 0.45 + (i // 2) * 1.2
        card(s, x, yy, dw, 1.08)
        icon_tile(s, ic, x + 0.22, yy + 0.25, 0.56)
        text(s, x + 0.95, yy + 0.2, dw - 1.15, 0.35, head, size=14, bold=True)
        text(s, x + 0.95, yy + 0.52, dw - 1.15, 0.55, body, size=11.5, color=TEXT2, spacing=1.05)


def s_demo(d: Deck):
    s = d.new("05  Impact & demo summary", "Demo flow: what the jury should notice",
              "About four minutes, live, with the real sensors. The same story plays in the browser replay.")  # fmt: skip
    steps = [
        ("check", "All sensors on", "Every fact is observed, solid green, each with the evidence behind it.", "observed", False),
        ("camera", "Cover the camera", "Failed in 0.2 s. Facts turn inferred (dashed) and the camera panel sketches what Pramana believes.", "inferred", True),
        ("walk", "Walk away", "\"Away from the desk\", worked out from the phone's walking rhythm, without the camera.", "inferred", False),
        ("sync", "Uncover the camera", "A tick: the guess is confirmed. Scoreboard: Pramana right, the last reading wrong.", "observed", False),
        ("mic", "Mute the microphone", "Speech becomes unknown instead of a guess, and is corrected when the microphone returns.", "unknown", False),
        ("chat", "Ask \"Can you see me?\"", "A spoken, honest answer. Any overclaim from the language model is blocked.", None, False),
    ]  # fmt: skip
    n = len(steps)
    sw = (W - 2 * MX - (n - 1) * 0.16) / n
    ly = TOP + 0.35
    line(s, MX + sw / 2, ly, W - MX - sw / 2, ly, color=LINE2, lw=1.25)
    for i, (ic, act, notice, status, key) in enumerate(steps):
        x = MX + i * (sw + 0.16)
        numbered(s, x + sw / 2, ly, i + 1, d=0.4, fill=INF if key else TEXT)
        y = ly + 0.42
        h = 3.6
        card(s, x, y, sw, h, border=INF if key else LINE, lw=1.5 if key else 0.75)
        if key:
            rect(s, x + 0.2, y - 0.14, 1.15, 0.28, fill=INF, r=0.08)
            text(
                s,
                x + 0.2,
                y - 0.14,
                1.15,
                0.28,
                "key moment",
                size=10,
                color=BG,
                bold=True,
                align=PP_ALIGN.CENTER,
                anchor=MSO_ANCHOR.MIDDLE,
            )
        icon_tile(s, ic, x + 0.2, y + 0.3, 0.52, color=FAIL if ic == "camera" else OBS)
        text(s, x + 0.2, y + 0.98, sw - 0.35, 0.25, "You do", size=10, color=TEXT3)
        text(s, x + 0.2, y + 1.2, sw - 0.35, 0.6, act, size=13.5, bold=True, spacing=1.0)
        text(s, x + 0.2, y + 1.85, sw - 0.35, 0.25, "Notice", size=10, color=TEXT3)
        text(s, x + 0.2, y + 2.07, sw - 0.35, 1.3, notice, size=11.5, color=TEXT2, spacing=1.08)
        if status:
            mark(s, x + sw - 0.35, y + 0.56, status, d=0.22)
    text(s, MX, 6.62, W - 2 * MX, 0.3,
         "Also on screen: Random failures, one click that breaks a sensor at random, and the history of any fact.",
         size=11.5, color=TEXT2)  # fmt: skip


def s_results(d: Deck):
    s = d.new("05  Impact & demo summary", "Measured on held-out recordings, against three baselines",
              "Two guided held-out sessions, about 6 minutes each; leave one session out; one sensor removed for the middle 70%.")  # fmt: skip
    tw = 8.45
    card(s, MX, TOP, tw, 3.9)
    heading(s, MX + 0.3, TOP + 0.22, 3.5, "Balanced accuracy", "chart")
    # legend
    lx = MX + 3.85
    rect(s, lx, TOP + 0.3, 0.16, 0.16, fill=TEXT, r=0.03)
    text(s, lx + 0.24, TOP + 0.25, 1.4, 0.25, "Pramana (ours)", size=10.5, color=TEXT2)
    rect(s, lx + 1.55, TOP + 0.3, 0.16, 0.16, fill=UNK, r=0.03)
    text(s, lx + 1.79, TOP + 0.25, 1.5, 0.25, "Best of 3 baselines", size=10.5, color=TEXT2)
    rect(s, lx + 3.35, TOP + 0.21, 1.2, 0.32, fill=LIFT, line=LINE2, r=0.06)
    text(
        s,
        lx + 3.35,
        TOP + 0.21,
        1.2,
        0.32,
        "Pramana leads",
        size=10,
        color=TEXT,
        align=PP_ALIGN.CENTER,
        anchor=MSO_ANCHOR.MIDDLE,
    )

    cols = [
        ("layers", "All sensors"),
        ("camera", "Camera failed"),
        ("mic", "Mic failed"),
        ("phone", "Phone failed"),
    ]
    rows = [
        ("laptop", "At the desk", [("0.97", "0.97"), ("0.95", "0.96"), ("0.97", "0.98"), ("0.97", "0.82")], [0, 0, 0, 1]),
        ("keyboard", "Typing", [("0.90", "0.87"), ("0.95", "0.86"), ("0.66", "0.69"), ("0.90", "0.88")], [1, 1, 0, 1]),
        ("chat", "Speech", [("0.92", "0.95"), ("0.92", "0.94"), ("0.50", "0.50"), ("0.92", "0.95")], [0, 0, 0, 0]),
        ("walk", "Your movement", [("0.95", "0.84"), ("0.88", "0.89"), ("0.97", "0.96"), ("0.73", "0.75")], [1, 0, 1, 0]),
    ]  # fmt: skip
    c0, cw = MX + 2.3, (tw - 2.45) / 4
    hy = TOP + 0.78
    line(s, MX + 0.3, hy - 0.08, MX + tw - 0.3, hy - 0.08, color=LINE)
    text(s, MX + 0.3, hy + 0.08, 1.5, 0.3, "Task", size=11, color=TEXT3)
    for j, (ic, name) in enumerate(cols):
        x = c0 + j * cw
        icon(s, ic, x + 0.12, hy + 0.08, 0.22, TEXT2)
        text(s, x + 0.42, hy + 0.07, cw - 0.45, 0.3, name, size=11, color=TEXT2)
        if j:
            line(s, x, hy, x, TOP + 3.75, color=LINE)
    y = hy + 0.5
    for ic, name, cells, wins in rows:
        line(s, MX + 0.3, y - 0.04, MX + tw - 0.3, y - 0.04, color=LINE)
        icon(s, ic, MX + 0.32, y + 0.17, 0.26, TEXT2)
        text(s, MX + 0.72, y + 0.15, 1.6, 0.35, name, size=13.5, bold=True)
        for j, ((ours, base), win) in enumerate(zip(cells, wins, strict=True)):
            x = c0 + j * cw
            if win:
                rect(s, x + 0.08, y + 0.06, cw - 0.16, 0.52, fill=LIFT, line=LINE2, r=0.08)
            text(s, x + 0.2, y + 0.1, cw - 0.3, 0.45,
                 [[(ours, {"bold": True, "size": 18, "color": TEXT}), (f"  / {base}", {"size": 12, "color": TEXT3})]],
                 anchor=MSO_ANCHOR.MIDDLE)  # fmt: skip
        y += 0.62

    # the numbers that matter most for trust
    x2 = MX + tw + 0.25
    kw = W - MX - x2
    stats = [
        ("shield", "0", "facts labelled observed without a healthy sensor"),
        ("sliders", "0.008", "calibration error with all sensors"),
        ("pulse", "98%", '"cannot tell" when speech could not be known'),
        ("walk", "0.996", "walking detection, public UCI HAR data"),
    ]
    yy = TOP
    for ic, big, small in stats:
        card(s, x2, yy, kw, 0.9)
        icon(s, ic, x2 + 0.22, yy + 0.3, 0.3)
        text(s, x2 + 0.68, yy + 0.2, 1.3, 0.5, big, size=22, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        line(s, x2 + 1.78, yy + 0.18, x2 + 1.78, yy + 0.72, color=LINE2)
        text(
            s,
            x2 + 1.92,
            yy + 0.15,
            kw - 2.05,
            0.65,
            small,
            size=10,
            color=TEXT2,
            anchor=MSO_ANCHOR.MIDDLE,
            spacing=1.02,
        )
        yy += 1.0

    y = TOP + 4.08
    hw = (W - 2 * MX - 0.25) / 2
    rect(s, MX, y, hw, 0.9, fill=CARD, line=INF, r=0.14, lw=1.25)
    icon(s, "gear", MX + 0.25, y + 0.3, 0.3, INF)
    text(s, MX + 0.68, y + 0.27, 1.2, 0.35, "Caveat", size=15, bold=True, color=INF)
    line(s, MX + 1.75, y + 0.2, MX + 1.75, y + 0.7, color=LINE2)
    text(s, MX + 1.9, y + 0.15, hw - 2.05, 0.6, "A small test: two sessions from one person in one room. Speech is slightly behind the baselines.",
         size=11, color=TEXT2, anchor=MSO_ANCHOR.MIDDLE)  # fmt: skip
    x = MX + hw + 0.25
    card(s, x, y, hw, 0.9)
    icon(s, "warning", x + 0.25, y + 0.3, 0.3, TEXT)
    text(
        s,
        x + 0.68,
        y + 0.17,
        2.6,
        0.6,
        "Wrong high-confidence claims",
        size=13,
        bold=True,
        anchor=MSO_ANCHOR.MIDDLE,
    )
    line(s, x + 3.3, y + 0.2, x + 3.3, y + 0.7, color=LINE2)
    text(s, x + 3.45, y + 0.15, hw - 3.6, 0.6, "1.3% with all sensors, 2.7% with the camera failed; baselines 0.5%, with no memory.",
         size=10.5, color=TEXT2, anchor=MSO_ANCHOR.MIDDLE)  # fmt: skip


def s_screen(d: Deck):
    s = d.new("05  Impact & demo summary", "On screen: how Pramana knows each fact",
              "Select any fact to open its history. The real dashboard, playing the demo replay (synthetic inputs).")  # fmt: skip
    pw = 8.7
    pic, ph = picture(
        s, SHOTS / "replay-6-fact-history.png", MX, TOP, pw, crop=(0.185, 0.245, 0.272, 0.452)
    )
    callouts = [  # (x, y) relative to the picture
        (1.0, 0.33, "How sure it was over two minutes. The line is solid, dashed or dotted for observed, inferred or remembered."),
        (1.0, 0.62, "What each sensor said: bars up for, down against. Red bands: the sensor had failed."),
        (1.0, 0.88, "Every change, with its cause, such as \"Inferred → Observed · Microphone back\"."),
    ]  # fmt: skip
    rx = MX + pw + 0.3
    rw = W - MX - rx
    for i, (fx, fy, note) in enumerate(callouts, 1):
        numbered(s, MX + fx * pw, TOP + fy * ph, i, d=0.36, fill=INF)
        y = TOP + (i - 1) * 0.78
        numbered(s, rx + 0.18, y + 0.2, i, d=0.32, fill=INF)
        text(s, rx + 0.45, y + 0.04, rw - 0.45, 0.75, note, size=11, color=TEXT2, spacing=1.05)
    sy = TOP + 2.45
    text(s, rx, sy, rw, 0.3, [[("Recovery scoreboard", {"bold": True, "size": 13})]])
    _, sh = picture(
        s, SHOTS / "replay-7-scoreboard.png", rx, sy + 0.38, rw, crop=(0.7425, 0.442, 0.02, 0.365)
    )
    text(s, rx, sy + 0.5 + sh, rw, 0.6, "A returning sensor grades Pramana's guesses, and keeping the last reading.",
         size=10.5, color=TEXT3)  # fmt: skip


# ----- AI track checklist ---------------------------------------------------------------------
def s_check_models(d: Deck):
    s = d.new("AI track checklist  ·  items 1–2 of 10", "Checklist 1–2: models used, and who provides them",
              "Five pretrained models used as they are, and one set of evidence models we trained ourselves.")  # fmt: skip
    checklist_tag(s, MX, TOP, 1, "Models used", 4.5)
    checklist_tag(s, MX + 6.1, TOP, 2, "Model / provider", 4.5)
    card(s, MX, TOP + 0.5, W - 2 * MX, 4.2)
    xs = [MX + 0.3, MX + 3.55, MX + 6.1, MX + 8.65, MX + 10.35]
    for head, x in zip(
        ("Model (item 1)", "Used for", "Provider (item 2)", "Runs on", "Licence"), xs, strict=True
    ):
        text(s, x, TOP + 0.68, 2.6, 0.3, head, size=11, color=TEXT3)
    groups = [
        ("Pretrained, used as is", [
            ("walk", "yolo26n-pose", "people, pose, hands, movement", "Ultralytics", "GPU", "AGPL-3.0"),
            ("pulse", "ast-finetuned-audioset", "sound events (speech, typing…)", "MIT, via Hugging Face", "GPU", "BSD-3-Clause"),
            ("mic", "whisper-small.en", "spoken question to text", "OpenAI, via Hugging Face", "GPU", "Apache-2.0"),
            ("chat", "gemma4:e2b", "answers from the facts", "Google, via Ollama", "GPU, local", "Apache-2.0"),
            ("cloud", "eleven_flash_v2_5", "speaks the answer", "ElevenLabs API", "Cloud, optional", "ElevenLabs terms"),
        ]),
        ("Trained by us", [
            ("nodes", "evidence models (9)", "per-sensor evidence for the fusion", "Pramana, scikit-learn", "CPU", "AGPL-3.0"),
        ]),
    ]  # fmt: skip
    y = TOP + 1.08
    for gname, rows in groups:
        text(
            s,
            MX + 0.3,
            y + 0.02,
            3,
            0.25,
            gname,
            size=10.5,
            color=INF if gname.startswith("Trained") else TEXT3,
        )
        y += 0.3
        for ic, model, use, provider, where, lic in rows:
            line(s, MX + 0.3, y - 0.02, W - MX - 0.3, y - 0.02, color=LINE)
            icon(s, ic, xs[0], y + 0.1, 0.24)
            text(s, xs[0] + 0.38, y + 0.08, 2.9, 0.3, model, size=12, font=MONO, color=TEXT)
            text(s, xs[1], y + 0.08, 2.45, 0.3, use, size=11.5, color=TEXT2)
            text(s, xs[2], y + 0.08, 2.45, 0.3, provider, size=12, color=TEXT)
            bw = 0.075 * len(where) + 0.32
            rect(s, xs[3], y + 0.07, bw, 0.3, fill=LIFT, line=LINE2, r=0.07)
            text(
                s,
                xs[3],
                y + 0.07,
                bw,
                0.3,
                where,
                size=10,
                color=TEXT,
                align=PP_ALIGN.CENTER,
                anchor=MSO_ANCHOR.MIDDLE,
            )
            text(s, xs[4], y + 0.08, 2.0, 0.3, lic, size=11, color=TEXT3)
            y += 0.46
        y += 0.08
    text(s, MX, TOP + 4.82, W - 2 * MX, 0.3,
         "No pretrained model was fine-tuned (item 4). Gemma, Whisper, YOLO and AST all run on the laptop's GPU; only ElevenLabs is a cloud service.",
         size=11.5, color=TEXT2)  # fmt: skip


def s_check_data(d: Deck):
    s = d.new("AI track checklist  ·  items 3–5 of 10", "Checklist 3–5: datasets, fine-tuning and training time",
              "Small, honest data: our own recordings for training and testing, public data only to validate.")  # fmt: skip
    items = [
        (3, "Dataset(s)", "database", "1,920", "labelled 0.5 s steps", [
            ("Own recordings", "3 guided workspace sessions, about 6 min each; labels come from the guided script"),
            ("Split", "s2 and s3 held out for testing; s1, used to tune the rules, trains only"),
            ("Public, validation only", "UCI HAR smartphone data (CC BY 4.0)"),
            ("Pretraining of the models", "COCO (YOLO), AudioSet (AST)"),
        ]),
        (4, "Fine-tuning details", "sliders", "None", "of the neural networks", [
            ("Trained instead", "9 per-sensor logistic-regression evidence models (scikit-learn, class-balanced)"),
            ("Kept in check", "each capped at the strength of the hand-written rules"),
            ("Calibrated", "one temperature per condition, fitted on the other session (0.93–1.27)"),
        ]),
        (5, "Training time", "stopwatch", "33 s", "on the CPU, all models", [
            ("Feature extraction", "about 4 min per session: one replay through YOLO and AST on the GPU, then cached"),
            ("Evaluation", "about 1 min, leave one session out, 4 conditions × 4 methods"),
        ]),
    ]  # fmt: skip
    cw = (W - 2 * MX - 0.4) / 3
    for i, (n, name, ic, big, unit, rows) in enumerate(items):
        x = MX + i * (cw + 0.2)
        card(s, x, TOP, cw, 4.95)
        rect(s, x + 0.25, TOP + 0.25, 1.55, 0.3, fill=LIFT, line=LINE2, r=0.08)
        text(
            s,
            x + 0.25,
            TOP + 0.25,
            1.55,
            0.3,
            f"Checklist item {n}",
            size=10,
            color=TEXT2,
            font=MONO,
            align=PP_ALIGN.CENTER,
            anchor=MSO_ANCHOR.MIDDLE,
        )
        icon(s, ic, x + cw - 0.58, TOP + 0.24, 0.32)
        text(s, x + 0.25, TOP + 0.68, cw - 0.5, 0.4, name, size=17, bold=True)
        text(
            s,
            x + 0.25,
            TOP + 1.12,
            cw - 0.5,
            0.6,
            [[(big, {"bold": True, "size": 30}), (f"  {unit}", {"size": 12, "color": TEXT2})]],
            anchor=MSO_ANCHOR.MIDDLE,
        )
        y = TOP + 1.95
        for head, body in rows:
            line(s, x + 0.25, y - 0.06, x + cw - 0.25, y - 0.06, color=LINE)
            text(s, x + 0.25, y, cw - 0.5, 0.75, [[(head, {"bold": True, "color": TEXT, "size": 11.5})], [(body, {})]],
                 size=11, color=TEXT2, space=1, spacing=1.04)  # fmt: skip
            y += 0.74


def s_check_runtime(d: Deck):
    s = d.new("AI track checklist  ·  items 6–7 of 10", "Checklist 6–7: token usage and end-to-end latency",
              "Measured on the build laptop. Token counts are Ollama's own, the median of three runs.")  # fmt: skip
    lw = 6.35
    checklist_tag(s, MX, TOP, 6, "Token usage, 3 scenarios", lw)
    card(s, MX, TOP + 0.5, lw, 4.45)
    xs = [MX + 0.3, MX + 3.0, MX + 3.75, MX + 4.5, MX + 5.25]
    for head, x in zip(("Scenario", "Prompt", "Answer", "Total", "Time"), xs, strict=True):
        text(s, x, TOP + 0.72, 1.6, 0.3, head, size=11, color=TEXT3)
    rows = [
        ("layers", "All sensors working", '"What is happening?"', "898", "29", "927", "0.38 s"),
        ("camera", "Camera failed", '"Can you see me?"', "940", "32", "972", "0.39 s"),
        ("mic", "Microphone failed", '"Is anyone talking?"', "1,083", "17", "1,100", "0.33 s"),
    ]
    y = TOP + 1.1
    for ic, cond, q, *vals in rows:
        line(s, MX + 0.3, y - 0.04, MX + lw - 0.3, y - 0.04, color=LINE)
        icon(s, ic, xs[0], y + 0.14, 0.24, TEXT2)
        text(
            s,
            xs[0] + 0.36,
            y + 0.06,
            2.6,
            0.6,
            [[(cond, {"bold": True, "size": 12.5})], [(q, {"size": 11, "color": TEXT2})]],
            space=0,
        )
        for v, x in zip(vals, xs[1:], strict=True):
            text(s, x, y + 0.14, 0.9, 0.3, v, size=13, font=MONO, color=TEXT, bold=x == xs[3])
        y += 0.78
    rect(s, MX + 0.3, y + 0.08, 0.04, 0.85, fill=INF, r=0)
    text(s, MX + 0.48, y + 0.04, lw - 0.8, 1.0,
         "In the third case Gemma drafted \"No one is speaking\" although the microphone had failed. The checker blocked it and Pramana answered \"Cannot tell\" instead. All tokens are processed locally; ElevenLabs receives only the answer's 100–200 characters.",
         size=10.5, color=TEXT2, spacing=1.06)  # fmt: skip

    x = MX + lw + 0.3
    rw = W - MX - x
    checklist_tag(s, x, TOP, 7, "End-to-end latency", rw)
    card(s, x, TOP + 0.5, rw, 4.45)
    text(
        s,
        x + 0.3,
        TOP + 0.72,
        rw - 0.6,
        0.3,
        "Spoken question → spoken answer",
        size=12,
        color=TEXT2,
    )
    text(s, x + 0.3, TOP + 1.0, rw - 0.6, 0.8, "≈ 1.3–1.5 s", size=38, bold=True)
    # the answer's time as one bar, split by stage
    bx, bw, by = x + 0.3, rw - 0.6, TOP + 1.95
    parts = [
        ("Whisper", 0.12, "5C6066"),
        ("Gemma 4", 0.40, "8A8E94"),
        ("ElevenLabs voice", 0.80, "C9CACD"),
    ]
    total = sum(p[1] for p in parts)
    px = bx
    for name, sec, color in parts:
        pw = bw * sec / total
        rect(s, px, by, pw - 0.03, 0.3, fill=color, r=0.04)
        px += pw
    lx = bx
    for name, sec, color in parts:
        rect(s, lx, by + 0.45, 0.16, 0.16, fill=color, r=0.03)
        label = f"{name} {sec:.2f} s"
        text(s, lx + 0.24, by + 0.41, 2.2, 0.3, label, size=10, color=TEXT2)
        lx += 0.072 * len(label) + 0.5
    small = [("Sensor failure detected", "0.2 s"), ("Pose, per camera frame", "21–33 ms"),
             ("Sound, per 2 s window", "≈ 36 ms"), ("Facts updated", "every 0.5 s")]  # fmt: skip
    y = TOP + 3.05
    sw = (rw - 0.6) / 2
    for i, (name, val) in enumerate(small):
        sx = x + 0.3 + (i % 2) * sw
        sy = y + (i // 2) * 0.88
        rect(s, sx, sy, sw - 0.12, 0.76, fill=RAISED, line=LINE2, r=0.1)
        text(s, sx + 0.18, sy + 0.1, sw - 0.4, 0.25, name, size=10, color=TEXT3)
        text(s, sx + 0.18, sy + 0.34, sw - 0.4, 0.35, val, size=16, bold=True, font=MONO)


def s_check_system(d: Deck):
    s = d.new("AI track checklist  ·  items 8–10 of 10", "Checklist 8–10: hardware, retrieval and the pipeline",
              "One consumer laptop, no vector database, and an agent grounded on live sensor facts.")  # fmt: skip
    hw = (W - 2 * MX - 0.25) / 2
    checklist_tag(s, MX, TOP, 8, "GPU used + VRAM / memory", hw)
    card(s, MX, TOP + 0.5, hw, 1.95)
    icon(s, "gpu", MX + 0.3, TOP + 0.78, 0.36)
    text(
        s,
        MX + 0.8,
        TOP + 0.74,
        hw - 1.0,
        0.4,
        "NVIDIA RTX 5050 Laptop GPU, 8 GB",
        size=15,
        bold=True,
    )
    bx, bw, by = MX + 0.3, hw - 0.6, TOP + 1.38
    rect(s, bx, by, bw, 0.3, fill=RAISED, line=LINE2, r=0.05)
    rect(s, bx, by, bw * 4.2 / 8, 0.3, fill="C9CACD", r=0.05)
    text(
        s,
        bx,
        by + 0.38,
        bw,
        0.3,
        [
            [
                ("3.9–4.2 GB used", {"bold": True, "color": TEXT}),
                ("  of 8 GB, with YOLO, AST, Whisper and Gemma all loaded", {}),
            ]
        ],
        size=11,
        color=TEXT2,
    )
    text(
        s,
        bx,
        by + 0.7,
        bw,
        0.3,
        "CPU Intel i7-13620H  ·  24 GB RAM  ·  Windows 11",
        size=11,
        color=TEXT3,
    )

    x = MX + hw + 0.25
    checklist_tag(s, x, TOP, 9, "Embedding / vector DB", hw)
    card(s, x, TOP + 0.5, hw, 1.95)
    icon(s, "database", x + 0.3, TOP + 0.78, 0.36, TEXT2)
    text(s, x + 0.8, TOP + 0.74, hw - 1.0, 0.4, "Not used", size=15, bold=True)
    text(s, x + 0.3, TOP + 1.3, hw - 0.6, 1.0,
         "Pramana is not RAG. The language model receives the current structured facts directly, about 900–1,100 tokens per question, so there is nothing to embed or retrieve, and no stale document can leak into an answer.",
         size=11.5, color=TEXT2, spacing=1.08)  # fmt: skip

    y = TOP + 2.7
    checklist_tag(s, MX, y, 10, "RAG / Agent / Multimodal pipeline", 8)
    card(s, MX, y + 0.5, W - 2 * MX, 1.85)
    stages = [("devices", "Sensors", "camera, mic, phone"), ("eye", "Perception", "YOLO26, AST"),
              ("pulse", "Health", "per stream"), ("nodes", "Fusion", "health × trust"),
              ("checklist", "Facts", "4 statuses"), ("chat", "Agent", "Gemma + checker"),
              ("mic", "Out", "voice, MCP")]  # fmt: skip
    n = len(stages)
    sw = (W - 2 * MX - 0.6) / n
    for i, (ic, name, note) in enumerate(stages):
        sx = MX + 0.3 + i * sw
        icon_tile(s, ic, sx + 0.05, y + 0.95, 0.5)
        text(s, sx + 0.62, y + 0.92, sw - 0.65, 0.3, name, size=12.5, bold=True)
        text(s, sx + 0.62, y + 1.18, sw - 0.65, 0.5, note, size=9.5, color=TEXT2, spacing=1.0)
        if i < n - 1:
            line(
                s,
                sx + sw - 0.12,
                y + 1.2,
                sx + sw + 0.02,
                y + 1.2,
                color=TEXT2,
                lw=1.25,
                arrow=True,
            )
    # brackets: what is multimodal fusion, what is the agent
    bx0, bx1, bx2 = MX + 0.3, MX + 0.3 + 5 * sw - 0.15, MX + 0.3 + 7 * sw - 0.15
    yb = y + 1.78
    line(s, bx0, yb, bx1, yb, color=OBS, lw=1.25)
    line(s, bx1 + 0.15, yb, bx2, yb, color=INF, lw=1.25)
    text(
        s,
        bx0,
        yb + 0.06,
        5,
        0.3,
        "Multimodal: any subset of sensors, combined without retraining",
        size=10.5,
        color=OBS,
    )
    text(
        s,
        bx1 + 0.15,
        yb + 0.06,
        3.5,
        0.3,
        "Agent: grounded only on the facts",
        size=10.5,
        color=INF,
    )


# ----- closing ---------------------------------------------------------------------------------
def s_close(d: Deck, video: str | None):
    s = d.new("Thank you")
    cx, cy = W / 2, 1.75
    s.shapes.add_picture(str(A.glow), Inches(cx - 1.6), Inches(cy - 1.6), Inches(3.2), Inches(3.2))
    oval(s, cx, cy, 1.45, line=INF, lw=2.0, dash=MSO_LINE_DASH_STYLE.DASH)
    oval(s, cx, cy, 0.5, fill=OBS)
    text(s, MX, 2.72, W - 2 * MX, 0.7, "Pramana", size=40, bold=True, align=PP_ALIGN.CENTER)
    text(
        s,
        MX,
        3.42,
        W - 2 * MX,
        0.5,
        "AI that knows how it knows",
        size=18,
        color=TEXT2,
        align=PP_ALIGN.CENTER,
    )
    actions = [
        ("link", "Explore the source", REPO.replace("https://", ""), "Code, tests, results and every script behind the numbers"),
        ("video", "Watch the demo", video.replace("https://", "") if video else "5-minute video, in the submission", "Live, with the real sensors failing one by one"),
        ("play", "Run it, no sensors needed", "uv run pramana demo", "Plays the demo replay in your browser"),
    ]  # fmt: skip
    aw = (W - 2 * MX - 0.5) / 3
    for i, (ic, head, val, note) in enumerate(actions):
        x = MX + i * (aw + 0.25)
        y = 4.2
        card(s, x, y, aw, 2.45, border=LINE2)
        icon_tile(s, ic, x + 0.25, y + 0.25, 0.56)
        text(s, x + 0.25, y + 0.98, aw - 0.5, 0.35, head, size=15, bold=True)
        text(
            s,
            x + 0.25,
            y + 1.38,
            aw - (1.9 if i == 0 else 0.5),
            0.5,
            val,
            size=10.5 if i == 0 else 12,
            font=MONO,
            color=TEXT,
        )
        text(
            s, x + 0.25, y + 1.85, aw - (1.9 if i == 0 else 0.5), 0.5, note, size=10.5, color=TEXT2
        )
        if i == 0:
            s.shapes.add_picture(
                str(A.qr(REPO)), Inches(x + aw - 1.55), Inches(y + 0.95), Inches(1.3), Inches(1.3)
            )
    text(s, MX, 6.78, W - 2 * MX, 0.3,
         "Built with an AI coding assistant (Kiro); design reviewed with ChatGPT. Third-party models, data and licences: docs/REQUIREMENTS.md §13. Licensed AGPL-3.0.",
         size=10, color=TEXT3, align=PP_ALIGN.CENTER)  # fmt: skip


def main() -> int:
    global A
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-id", default=None, help="shown on slide 1 when given")
    parser.add_argument("--video", default=None, help="demo video link for the closing slide")
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()
    A = Assets()
    d = Deck()
    s_cover(d, args.project_id)
    s_problem(d)
    s_challenge(d)
    s_architecture(d)
    s_built(d)
    s_ai(d)
    s_impact(d)
    s_demo(d)
    s_results(d)
    s_screen(d)
    s_check_models(d)
    s_check_data(d)
    s_check_runtime(d)
    s_check_system(d)
    s_close(d, args.video)
    d.number_pages()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    d.prs.save(out)
    print(out, f"({len(d.slides)} slides)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
