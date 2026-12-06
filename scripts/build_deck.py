"""Build the SNH'26 submission deck (docs/deck/Pramana-SNH26.pptx) in the official PPT format.

    python scripts/build_deck.py [--project-id ID]

Needs python-pptx, which is not a project dependency (run it from a separate environment:
`uv venv %USERPROFILE%\\deckenv` then `uv pip install --python ... python-pptx`). The look follows
the dashboard: graphite surfaces, and colour only for how a fact is known. Every number on the
slides comes from docs/results/ and docs/PROGRESS.md.
"""

# ruff: noqa: E501  (slide layout: one shape per line reads better than wrapped calls)
from __future__ import annotations

import argparse
from pathlib import Path

from lxml import etree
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

BG, DEEP, CARD, RAISED = "141415", "0F0F10", "19191B", "232325"
LINE, LINE2 = "2A2A2D", "38383C"
TEXT, TEXT2, TEXT3 = "EDEDED", "A1A1A6", "85858B"
OBS, INF, REM, UNK, FAIL = "4CC38A", "D9A54A", "8E9CB9", "77777E", "E5484D"
SANS, SEMI, LIGHT, MONO = "Segoe UI", "Segoe UI Semibold", "Segoe UI Light", "Consolas"

W, H = 13.333, 7.5
MX = 0.7  # side margin
TOTAL = 11


def rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h)


# ----- primitives ---------------------------------------------------------------------------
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


def mark(slide, cx, cy, status, d=0.16):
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
         anchor=MSO_ANCHOR.TOP, space=4, spacing=1.12):  # fmt: skip
    """``paras``: a string, or a list of paragraphs; a paragraph is a string or a list of
    (text, overrides) segments, where overrides may set size, color, font."""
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
            f.color.rgb = rgb(style.get("color", color))
    return tb


def bullets(slide, x, y, w, h, items, size=14, color=TEXT2, dot=TEXT3, gap=8, lead=None):
    """Bullets drawn as small dots, with an optional bold lead-in per item."""
    paras = []
    for item in items:
        if isinstance(item, tuple):
            head, body = item
            paras.append([("•  ", {"color": dot}), (head, {"color": TEXT, "font": SEMI}),
                          (f"  {body}" if body else "", {})])  # fmt: skip
        else:
            paras.append([("•  ", {"color": dot}), (item, {})])
    return text(slide, x, y, w, h, paras, size=size, color=color, space=gap)


def chip(slide, x, y, label, color=TEXT2, border=LINE2, size=11, pad=0.14, h=0.32, w=None):
    w = w or 0.075 * len(label) * size / 11 + 2 * pad
    rect(slide, x, y, w, h, fill=RAISED, line=border, r=0.08)
    text(slide, x, y, w, h, label, size=size, color=color, align=PP_ALIGN.CENTER,
         anchor=MSO_ANCHOR.MIDDLE)  # fmt: skip
    return w


def card(slide, x, y, w, h, title=None, note=None, fill=CARD):
    rect(slide, x, y, w, h, fill=fill, line=LINE, r=0.14)
    if title:
        segs = [(title, {"font": SEMI, "size": 14, "color": TEXT})]
        if note:
            segs.append((f"   {note}", {"size": 11, "color": TEXT3}))
        text(slide, x + 0.25, y + 0.2, w - 0.5, 0.35, [segs])


def label_value(slide, x, y, w, label, value, vsize=16, vcolor=TEXT, vfont=SEMI):
    text(slide, x, y, w, 0.25, label, size=11, color=TEXT3)
    text(slide, x, y + 0.27, w, 0.6, value, size=vsize, color=vcolor, font=vfont)


def picture(slide, path, x, y, w, crop=(0, 0, 0, 0), border=True):
    pic = slide.shapes.add_picture(str(path), Inches(x), Inches(y), width=Inches(w))
    left, top, right, bottom = crop
    pic.crop_left, pic.crop_top, pic.crop_right, pic.crop_bottom = left, top, right, bottom
    # keep the width, scale the height to the cropped aspect
    full_w, full_h = pic.image.size
    vis_w, vis_h = full_w * (1 - left - right), full_h * (1 - top - bottom)
    pic.width = Inches(w)
    pic.height = Inches(w * vis_h / vis_w)
    if border:
        pic.line.color.rgb = rgb(LINE2)
        pic.line.width = Pt(0.75)
    return pic


# ----- slide frame ---------------------------------------------------------------------------
def new_slide(prs, number: int, section: str | None, title: str | None, lede: str | None = None):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = rgb(BG)
    if section:
        text(s, MX, 0.45, 8, 0.3, [[(section, {"font": MONO, "size": 12, "color": TEXT3})]])
    if title:
        text(s, MX, 0.78, W - 2 * MX, 0.6, title, size=28, font=SEMI, color=TEXT)
    if lede:
        text(s, MX, 1.38, W - 2 * MX - 1.2, 0.5, lede, size=14, color=TEXT2)
    # footer
    line(s, MX, 7.0, W - MX, 7.0, color=LINE)
    logo(s, MX, 7.12, d=0.18, color=TEXT3)
    text(s, MX + 0.3, 7.12, 7, 0.22, "Pramana   ·   SNH'26   ·   AI track   ·   MS Shamanth",
         size=9, color=TEXT3, font=MONO, anchor=MSO_ANCHOR.MIDDLE)  # fmt: skip
    text(s, W - MX - 2, 7.12, 2, 0.22, f"{number:02d} / {TOTAL:02d}", size=9, color=TEXT3,
         font=MONO, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)  # fmt: skip
    return s


def legend(slide, x, y, size=12, gap=0.32):
    for status, name, word in (
        ("observed", "Observed", "pratyaksha"),
        ("inferred", "Inferred", "anumana"),
        ("remembered", "Remembered", "smriti"),
        ("unknown", "Unknown", "no valid source"),
    ):
        mark(slide, x + 0.08, y + 0.13, status)
        text(slide, x + 0.28, y, 2.4, 0.3,
             [[(name, {"color": TEXT}), (f"  {word}", {"color": TEXT3, "size": size - 2})]],
             size=size)  # fmt: skip
        x += 2.25 if status != "remembered" else 2.6
    return x


# ----- slides ---------------------------------------------------------------------------------
def s01_cover(prs, project_id):
    s = new_slide(prs, 1, "01  Basic information", None)
    # a large version of the logo, drawn in the four line styles, on the right
    cx, cy = 10.75, 3.0
    oval(s, cx, cy, 3.9, line=LINE2, lw=1.0)
    oval(s, cx, cy, 3.05, line=REM, lw=1.75, dash=MSO_LINE_DASH_STYLE.ROUND_DOT)
    oval(s, cx, cy, 2.2, line=INF, lw=2.0, dash=MSO_LINE_DASH_STYLE.DASH)
    oval(s, cx, cy, 0.85, fill=OBS)

    logo(s, MX, 1.15, d=0.42)
    text(s, MX + 0.6, 1.13, 4, 0.5, "Pramana", size=20, font=SEMI)
    text(s, MX, 1.8, 8.0, 1.5, ["AI that knows", "how it knows"], size=42, font=SEMI, space=0,
         spacing=1.0)  # fmt: skip
    text(s, MX, 3.42, 7.4, 1.0,
         "A multimodal workspace AI that keeps working when the camera, microphone or phone "
         "fails, and labels every fact it reports as observed, inferred, remembered or unknown.",
         size=15, color=TEXT2, spacing=1.15)  # fmt: skip

    y = 4.6
    cells = [("Full name", "MS Shamanth"), ("Track", "AI"), ("Project ID", project_id),
             ("Project title", "Pramana")]  # fmt: skip
    cw = 1.95
    for i, (label, value) in enumerate(cells):
        x = MX + i * (cw + 0.15)
        rect(s, x, y, cw, 0.95, fill=CARD, line=LINE, r=0.12)
        missing = value.startswith("[")
        label_value(s, x + 0.2, y + 0.16, cw - 0.3, label, value,
                    vsize=15 if not missing else 12, vcolor=TEXT if not missing else INF)  # fmt: skip
    text(s, MX, 5.78, 8.2, 0.35,
         [[("Problem statement  ", {"color": TEXT3}),
           ("SNH-AI-04 SenseFusion: AI for Missing-Sensor Intelligence", {"color": TEXT})]],
         size=13)  # fmt: skip
    legend(s, MX, 6.3, size=12)


def s02_problem(prs):
    s = new_slide(prs, 2, "02  Problem & context",
                  "Sensors fail. Most systems keep reporting as if they hadn't.")  # fmt: skip
    # left: the problem
    card(s, MX, 1.7, 5.6, 2.35, "Problem statement", "SNH-AI-04 SenseFusion")
    text(s, MX + 0.25, 2.3, 5.1, 1.7,
         "Build an AI that understands its surroundings from several sensors and keeps working "
         "when one goes missing or degrades: it must detect the loss, estimate how reliable the "
         "rest still are, fill the gap with an honest temporary picture, quantify its "
         "uncertainty, never present a guess as an observation, and recalibrate when the sensor "
         "returns.", size=13, color=TEXT2, spacing=1.2)  # fmt: skip

    card(s, MX, 4.2, 5.6, 2.6, "Why it matters")
    bullets(s, MX + 0.25, 4.78, 5.15, 2.0, [
        ("Failures are routine.", "A lens gets covered, a room goes dark, a microphone is "
         "muted, a phone disconnects."),
        ("Silent failure is the danger.", "Fusion systems usually keep the last reading as if "
         "it were current, so decisions rest on stale data nobody can tell apart."),
        ("Trust needs provenance.", "Care, safety and automation need to know which facts were "
         "seen and which were guessed."),
    ], size=12, gap=7)  # fmt: skip

    # right: users and the official requirements
    x2 = MX + 5.85
    card(s, x2, 1.7, W - MX - x2, 1.75, "Target users")
    bullets(s, x2 + 0.25, 2.25, W - MX - x2 - 0.5, 1.3, [
        "Smart offices and workspaces: presence, focus, meeting state",
        "Assistive and elder-care monitoring, where a blocked camera must not read as all fine",
        "Robots, kiosks and edge devices with cheap, failure-prone sensors",
        "Builders of AI agents, who can read Pramana's facts over MCP",
    ], size=11, gap=2)  # fmt: skip

    card(s, x2, 3.6, W - MX - x2, 3.2, "Mapped hackathon challenge", "six required capabilities")
    rows = [
        ("R1", "Detect missing or degraded inputs", "Per-stream health check + reason"),
        ("R2", "Estimate reliability of the rest", "Health × trust weight per sensor"),
        ("R3", "Fill the gap temporarily", "Inferred facts + camera sketch"),
        ("R4", "Quantify uncertainty", "Calibrated probability + interval"),
        ("R5", "Never present inference as fact", "Status on every fact, 0 errors"),
        ("R6", "Recalibrate on recovery", "Self-check, trust rebuilt in 2 s"),
    ]
    y = 4.15
    for rid, need, how in rows:
        text(s, x2 + 0.25, y, 0.4, 0.4, rid, size=11, font=MONO, color=OBS)
        text(s, x2 + 0.65, y, 2.6, 0.4, need, size=11, color=TEXT)
        text(s, x2 + 3.3, y, W - MX - x2 - 3.5, 0.4, how, size=11, color=TEXT2)
        y += 0.43
        if rid != "R6":
            line(s, x2 + 0.25, y - 0.07, W - MX - 0.25, y - 0.07, color=LINE)


def s03_architecture(prs):
    s = new_slide(prs, 3, "03  Solution overview",
                  "Architecture: each sensor brings its own evidence",
                  "Runs entirely on one laptop. Only a spoken answer's text is sent to ElevenLabs.")  # fmt: skip
    top, hgt = 2.2, 3.45
    cols = [
        ("Sensors", [("Webcam", "640×480, 15 fps"), ("Microphone", "16 kHz array"),
                     ("Phone in pocket", "60 Hz, HTTPS + QR")]),
        ("Perception", [("YOLO26-pose", "+ ByteTrack"), ("AST", "AudioSet sounds"),
                        ("Motion features", "still, moving, walking")]),
        ("Health", [("Per stream", "OK · DEGRADED · FAILED"), ("15 failure kinds", "with reasons"),
                    ("Failure injector", "for tests and demos")]),
        ("Scene engine", [("Evidence per sensor", "rules + trained models"),
                          ("Health × trust", "weights per sensor (R2)"),
                          ("Markov memory", "fades at each state's pace")]),
    ]  # fmt: skip
    cw, gap = 2.12, 0.33
    x = MX
    for i, (head, items) in enumerate(cols):
        rect(s, x, top, cw, hgt, fill=CARD, line=LINE, r=0.14)
        text(s, x + 0.2, top + 0.18, cw - 0.4, 0.3, head, size=13, font=SEMI)
        y = top + 0.65
        for name, note in items:
            rect(s, x + 0.15, y, cw - 0.3, 0.8, fill=RAISED, line=LINE2, r=0.1)
            text(s, x + 0.3, y + 0.12, cw - 0.55, 0.3, name, size=12, color=TEXT)
            text(s, x + 0.3, y + 0.42, cw - 0.55, 0.3, note, size=10, color=TEXT3)
            y += 0.9
        if i < len(cols) - 1:
            line(s, x + cw + 0.03, top + hgt / 2, x + cw + gap - 0.03, top + hgt / 2,
                 color=TEXT3, lw=1.25, arrow=True)  # fmt: skip
        x += cw + gap

    # the facts, then what reads them
    fx = x
    fw = W - MX - fx
    rect(s, fx, top, fw, hgt, fill=CARD, line=OBS, r=0.14, lw=1.0)
    text(s, fx + 0.2, top + 0.18, fw - 0.4, 0.3, "Facts", size=13, font=SEMI)
    text(s, fx + 0.2, top + 0.5, fw - 0.4, 0.5,
         "value · probability · interval · evidence · statement", size=10, color=TEXT3)  # fmt: skip
    yy = top + 1.05
    for status, word in (("observed", "Observed"), ("inferred", "Inferred"),
                         ("remembered", "Remembered"), ("unknown", "Unknown")):  # fmt: skip
        mark(s, fx + 0.33, yy + 0.13, status)
        text(s, fx + 0.55, yy, fw - 0.7, 0.3, word, size=12, color=TEXT)
        yy += 0.42
    text(
        s,
        fx + 0.2,
        top + 2.8,
        fw - 0.4,
        0.6,
        "Observed only with a healthy sensor that measures it.",
        size=10,
        color=TEXT2,
    )

    # consumers along the bottom
    by = top + hgt + 0.38
    line(s, fx + fw / 2, top + hgt, fx + fw / 2, by - 0.05, color=TEXT3, lw=1.25, arrow=True)
    outs = [
        ("Dashboard", "ledger, history, camera sketch"),
        ("Ask Pramana", "Whisper → Gemma 4 → checker"),
        ("MCP server", "5 read-only tools for agents"),
        ("Record & replay", "exact replay, training, tests"),
    ]
    ow = (W - 2 * MX - 3 * 0.2) / 4
    for i, (name, note) in enumerate(outs):
        ox = MX + i * (ow + 0.2)
        rect(s, ox, by, ow, 0.72, fill=CARD, line=LINE, r=0.12)
        text(s, ox + 0.2, by + 0.12, ow - 0.4, 0.3, name, size=12, font=SEMI)
        text(s, ox + 0.2, by + 0.42, ow - 0.4, 0.3, note, size=10, color=TEXT3)
    line(s, MX + 0.2, by - 0.05, W - MX - 0.2, by - 0.05, color=LINE2, lw=0.75)
    # revalidation loop note
    text(s, MX + 2.45, top - 0.4, 9.5, 0.3,
         [[("↺  ", {"color": OBS}), ("When a failed sensor returns, Pramana checks what it "
           "believed during the outage against it (R6).", {})]], size=11, color=TEXT2)  # fmt: skip


def s04_built(prs):
    s = new_slide(prs, 4, "03  Solution overview",
                  "What was built during the hackathon, 1–4 December")  # fmt: skip
    lw = 5.85
    card(s, MX, 1.6, lw, 3.45, "Built from scratch")
    bullets(s, MX + 0.25, 2.15, lw - 0.5, 2.9, [
        ("Three live sensors", "with the phone streaming over local HTTPS from a QR code"),
        ("Health checks", "for 15 failure kinds, plus an injector to cause them on demand"),
        ("Scene engine", "six facts, four ways of knowing, calibrated probabilities"),
        ("Data pipeline", "recording, exact replay, guided protocol, training, held-out "
         "evaluation against three baselines"),
        ("Dashboard", "fact ledger, fact history, camera sketch, recovery scoreboard"),
        ("Ask Pramana", "voice questions, grounded answers, claim checker, MCP server"),
        ("Replay without sensors", "the whole demo plays in a browser"),
    ], size=11.5, gap=3)  # fmt: skip

    card(s, MX, 5.2, lw, 1.6, "Key technologies")
    techs = ["Python 3.12", "PyTorch CUDA", "Ultralytics YOLO26", "Transformers", "Ollama",
             "Gemma 4", "Whisper", "scikit-learn", "FastAPI", "WebSockets", "React", "TypeScript",
             "Vite", "MCP SDK", "ElevenLabs", "OpenCV"]  # fmt: skip
    x, y = MX + 0.25, 5.68
    for t in techs:
        w = 0.068 * len(t) + 0.2
        if x + w > MX + lw - 0.2:
            x, y = MX + 0.25, y + 0.36
        chip(s, x, y, t, size=10, h=0.28, w=w)
        x += w + 0.07

    px = MX + lw + 0.3
    pw = W - MX - px
    picture(s, SHOTS / "replay-2-left-while-camera-off.png", px, 1.6, pw,
            crop=(0.165, 0.0, 0.0, 0.38))  # fmt: skip
    text(s, px, 5.95, pw, 0.6,
         "The camera has failed and the user has walked away. Pramana infers \"Away from the "
         "desk\" from the phone, marks it inferred, and sketches the empty chair. Demo replay, "
         "synthetic inputs.", size=10.5, color=TEXT3)  # fmt: skip
    text(s, px, 6.62, pw, 0.2, "57 automated tests  ·  3 recorded sessions  ·  "
         "tags v0.25 → v1.0", size=10, color=TEXT3, font=MONO)  # fmt: skip


def s05_ai(prs):
    s = new_slide(prs, 5, "04  AI track",
                  "AI approach: multimodal fusion that weighs its own evidence")  # fmt: skip
    x = MX
    for t in (
        "Multimodal fusion",
        "Computer vision",
        "Audio events",
        "Speech in and out",
        "LLM agent + guardrail",
        "Probabilistic reasoning",
        "Agent tools (MCP)",
    ):
        x += chip(s, x, 1.55, t, color=TEXT, size=11, h=0.34, pad=0.12) + 0.1

    rows = [
        ("Pose and people", "YOLO26n-pose + ByteTrack",
         "Person at the desk, facing, hands at keyboard height, movement, a second person"),
        ("Sound events", "AST, AudioSet (527 classes)",
         "Speech, typing, footsteps, door and knock, grouped from AudioSet classes"),
        ("Phone motion", "Signal features + rules",
         "Still, moving or walking, and whether the phone is carried at all"),
        ("Scene engine", "Per-sensor evidence models, HMM",
         "Fuses whatever works, weighted by health and trust; labels each fact's status"),
        ("Ask Pramana", "Whisper small.en → Gemma 4 E2B",
         "Answers from the facts only; a checker blocks claims no healthy sensor supports"),
        ("Voice", "ElevenLabs eleven_flash_v2_5",
         "Speaks the answer; browser voice as fallback; only the text is sent"),
    ]  # fmt: skip
    top = 2.2
    rect(s, MX, top, W - 2 * MX, 3.55, fill=CARD, line=LINE, r=0.14)
    c1, c2, c3 = MX + 0.3, MX + 2.55, MX + 5.55
    for head, cx in (("Component", c1), ("Model", c2), ("What it does", c3)):
        text(s, cx, top + 0.2, 3, 0.3, head, size=11, color=TEXT3)
    y = top + 0.55
    for comp, model, does in rows:
        line(s, MX + 0.3, y, W - MX - 0.3, y, color=LINE)
        text(s, c1, y + 0.12, 2.2, 0.4, comp, size=12.5, font=SEMI)
        text(s, c2, y + 0.13, 2.9, 0.4, model, size=11.5, color=TEXT, font=MONO)
        text(s, c3, y + 0.12, W - MX - c3 - 0.3, 0.45, does, size=12, color=TEXT2)
        y += 0.49

    card(s, MX, 5.95, W - 2 * MX, 0.85)
    text(s, MX + 0.3, 6.1, W - 2 * MX - 0.6, 0.6,
         [[("Key idea  ", {"font": SEMI, "color": TEXT}),
           ("Each sensor has its own evidence model, so any subset of sensors combines without "
            "retraining. Beliefs fade at the speed each state really changes, and a fact counts "
            "as observed only while a healthy sensor that measures it directly supports it.", {})]],
         size=12.5, color=TEXT2, spacing=1.15)  # fmt: skip


def s06_impact(prs):
    s = new_slide(prs, 6, "05  Impact & demo summary",
                  "Keeps working when a sensor fails, and says how it knows")  # fmt: skip
    cw = (W - 2 * MX - 0.3) / 2
    card(s, MX, 1.6, cw, 2.55, "Expected impact")
    bullets(s, MX + 0.25, 2.15, cw - 0.5, 2.1, [
        ("Keeps working.", "Typing tracked at 0.95 with the camera off; the best baseline "
         "manages 0.86."),
        ("Can be trusted.", "No fact was ever labelled observed without a healthy sensor that "
         "observes it, in any test condition."),
        ("Private and cheap.", "Runs offline on one laptop; no images or audio leave it."),
        ("Reusable.", "Other AI agents read the facts over MCP."),
    ], size=12, gap=5)  # fmt: skip

    x2 = MX + cw + 0.3
    card(s, x2, 1.6, cw, 2.55, "Key differentiators")
    bullets(s, x2 + 0.25, 2.15, cw - 0.5, 2.1, [
        ("Four ways of knowing", "on every fact, from Indian epistemology: pratyaksha, "
         "anumana, smriti."),
        ("Grades itself.", "When a sensor returns, Pramana scores its guesses against it, and "
         "against keeping the last reading."),
        ("Shows its working.", "Each fact's history: evidence for and against, and why it "
         "changed."),
        ("Honest voice.", "Every answer is checked against the facts."),
    ], size=12, gap=5)  # fmt: skip

    card(s, MX, 4.3, W - 2 * MX, 2.5, "Demo flow", "what the jury should notice")
    steps = [
        ("All sensors on", "every fact solid green, each with its evidence", "observed"),
        ("Cover the camera", "failed in 0.2 s; facts turn dashed; the panel sketches the scene",
         "inferred"),
        ("Walk away blind", "the phone's walking rhythm gives \"Away from the desk\"",
         "inferred"),
        ("Camera returns", "a tick: confirmed; scoreboard: Pramana right, last reading wrong",
         "observed"),
        ("Mute the microphone", "speech becomes unknown; when it returns it corrects itself",
         "unknown"),
        ("Ask by voice", "\"Can you see me?\" with the camera covered: an honest spoken answer",
         "remembered"),
    ]  # fmt: skip
    sw = (W - 2 * MX - 0.5) / 6
    for i, (head, body, status) in enumerate(steps):
        sx = MX + 0.25 + i * sw
        text(s, sx, 4.92, 0.5, 0.3, f"{i + 1}", size=12, font=MONO, color=TEXT3)
        mark(s, sx + 0.45, 5.05, status, d=0.14)
        text(s, sx, 5.35, sw - 0.15, 0.35, head, size=12.5, font=SEMI)
        text(s, sx, 5.72, sw - 0.2, 1.0, body, size=11, color=TEXT2, spacing=1.15)
        if i < len(steps) - 1:
            line(s, sx + 0.75, 5.05, sx + sw - 0.1, 5.05, color=LINE2, lw=0.75)


def s07_results(prs):
    s = new_slide(prs, 7, "05  Impact & demo summary",
                  "Measured on held-out recordings, against three baselines",
                  "Two guided sessions (s2, s3, about 6 minutes each) that no rule or model was "
                  "tuned on. Leave one session out; one sensor removed for the middle 70%.")  # fmt: skip
    tw = 7.9
    rect(s, MX, 2.1, tw, 3.4, fill=CARD, line=LINE, r=0.14)
    cols = ["All sensors", "Camera failed", "Mic failed", "Phone failed"]
    rows = [
        ("At the desk", ["0.97 · 0.97", "0.95 · 0.96", "0.97 · 0.98", "0.97 · 0.82"],
         [False, False, False, True]),
        ("Typing", ["0.90 · 0.87", "0.95 · 0.86", "0.66 · 0.69", "0.90 · 0.88"],
         [True, True, False, True]),
        ("Speech", ["0.92 · 0.95", "0.92 · 0.94", "0.50 · 0.50", "0.92 · 0.95"],
         [False, False, False, False]),
        ("Your movement", ["0.95 · 0.84", "0.88 · 0.89", "0.97 · 0.96", "0.73 · 0.75"],
         [True, False, False, False]),
    ]  # fmt: skip
    x0, cwid = MX + 2.2, (tw - 2.4) / 4
    text(s, MX + 0.3, 2.3, 2, 0.3, "Balanced accuracy", size=11, color=TEXT3)
    for j, c in enumerate(cols):
        text(s, x0 + j * cwid, 2.3, cwid, 0.3, c, size=11, color=TEXT3, align=PP_ALIGN.CENTER)
    y = 2.72
    for name, cells, win in rows:
        line(s, MX + 0.3, y, MX + tw - 0.3, y, color=LINE)
        text(s, MX + 0.3, y + 0.2, 2, 0.35, name, size=13, font=SEMI)
        for j, (cell, w) in enumerate(zip(cells, win, strict=True)):
            ours, base = cell.split(" · ")
            text(s, x0 + j * cwid, y + 0.17, cwid, 0.4,
                 [[(ours, {"color": OBS if w else TEXT, "font": SEMI if w else MONO, "size": 16}),
                   (f"  {base}", {"color": TEXT3, "size": 11})]],
                 font=MONO, align=PP_ALIGN.CENTER)  # fmt: skip
        y += 0.62
    text(s, MX + 0.3, 5.12, tw - 0.6, 0.3,
         [[("Pramana", {"color": TEXT}), ("  ·  best baseline.  ", {"color": TEXT3}),
           ("Green", {"color": OBS}), (" where Pramana leads.", {"color": TEXT3})]],
         size=10.5)  # fmt: skip

    x2 = MX + tw + 0.3
    kw = W - MX - x2
    stats = [
        ("0", "facts labelled observed without a healthy sensor that observes it", OBS),
        ("0.008", "calibration error with all sensors (0.015–0.040 with one failed)", TEXT),
        ("98%", "of steps where speech was impossible to know, Pramana said \"cannot tell\"",
         TEXT),
        ("0.996", "walking detection on public phone data (UCI HAR), no training on it", TEXT),
    ]  # fmt: skip
    y = 2.1
    for big, small, color in stats:
        rect(s, x2, y, kw, 0.78, fill=CARD, line=LINE, r=0.12)
        text(s, x2 + 0.22, y + 0.14, 1.3, 0.5, big, size=22, font=SEMI, color=color)
        text(s, x2 + 1.45, y + 0.13, kw - 1.6, 0.6, small, size=10.5, color=TEXT2)
        y += 0.87

    card(s, MX, 5.65, W - 2 * MX, 1.15)
    text(s, MX + 0.3, 5.82, W - 2 * MX - 0.6, 0.9,
         [[("Where it falls short  ", {"font": SEMI, "color": TEXT}),
           ("Wrong while claiming 80% or more on 1.3% of steps with all sensors and 2.7% with the "
            "camera failed, against 0.5% for the baselines, which keep no memory. Speech is "
            "slightly behind. Two sessions from one person in one room is a small test; every "
            "number and its script is in the repository.", {})]],
         size=12, color=TEXT2, spacing=1.15)  # fmt: skip


def s08_showcase(prs):
    s = new_slide(prs, 8, "05  Impact & demo summary",
                  "On screen: how it knows, and how often its guesses were right")  # fmt: skip
    lw = 7.9
    pic = picture(s, SHOTS / "replay-6-fact-history.png", MX, 1.6, lw,
                  crop=(0.185, 0.245, 0.272, 0.452))  # fmt: skip
    below = (pic.top + pic.height) / 914400 + 0.18
    text(s, MX, below, lw, 0.9,
         [[("Fact history  ", {"font": SEMI, "color": TEXT}),
           ("Select any fact: its probability over two minutes, drawn solid, dashed or dotted "
            "for how it was known; each sensor's evidence for (up) and against (down); when "
            "sensors failed; each change with its cause.", {})]], size=11.5, color=TEXT2)  # fmt: skip
    px = MX + lw + 0.35
    pw = W - MX - px
    pic = picture(s, SHOTS / "replay-7-scoreboard.png", px, 1.6, pw,
                  crop=(0.7425, 0.442, 0.02, 0.29))  # fmt: skip
    below = (pic.top + pic.height) / 914400 + 0.18
    text(s, px, below, pw, 1.2,
         [[("Recovery scoreboard  ", {"font": SEMI, "color": TEXT}),
           ("Every time a sensor returns, Pramana's guesses during the outage are checked "
            "against it, and so is keeping the last reading.", {})]], size=11.5, color=TEXT2)  # fmt: skip
    rect(s, px, below + 1.05, pw, 1.05, fill=CARD, line=LINE, r=0.12)
    text(s, px + 0.22, below + 1.18, pw - 0.44, 0.85,
         [[("Random failures  ", {"font": SEMI, "color": TEXT}),
           ("One click breaks one sensor at a time in a random way, so the jury can watch it "
            "adapt and recover live.", {})]], size=11, color=TEXT2)  # fmt: skip
    text(s, MX, 6.55, W - 2 * MX, 0.3, "Demo replay, synthetic inputs. The live dashboard is "
         "the same page.", size=10, color=TEXT3)  # fmt: skip


def s09_models(prs):
    s = new_slide(prs, 9, "AI track checklist  ·  1 of 2",
                  "Models, data and training")  # fmt: skip
    rect(s, MX, 1.55, W - 2 * MX, 2.95, fill=CARD, line=LINE, r=0.14)
    head = ["Model", "Provider", "Used for", "Runs on", "Licence"]
    xs = [MX + 0.3, MX + 3.25, MX + 5.35, MX + 8.35, MX + 10.05]
    for h_, x in zip(head, xs, strict=True):
        text(s, x, 1.72, 2.5, 0.3, h_, size=11, color=TEXT3)
    rows = [
        ("yolo26n-pose.pt", "Ultralytics", "people and pose", "GPU, FP16", "AGPL-3.0"),
        ("ast-finetuned-audioset-10-10-0.4593", "MIT, via Hugging Face", "sound events", "GPU",
         "BSD-3-Clause"),
        ("whisper-small.en", "OpenAI, via Hugging Face", "speech to text", "GPU", "Apache-2.0"),
        ("gemma4:e2b", "Google, via Ollama", "answers from facts", "GPU, local", "Apache-2.0"),
        ("eleven_flash_v2_5", "ElevenLabs API", "spoken answers", "cloud, optional", "ToS"),
        ("Evidence models", "trained here, scikit-learn", "per-sensor evidence", "CPU", "AGPL-3.0"),
    ]  # fmt: skip
    y = 2.05
    for row in rows:
        line(s, MX + 0.3, y, W - MX - 0.3, y, color=LINE)
        for k, (val, x) in enumerate(zip(row, xs, strict=True)):
            width = (xs[k + 1] - x - 0.1) if k < 4 else W - MX - x - 0.3
            text(s, x, y + 0.09, width, 0.35, val, size=10.5 if k == 0 else 11.5,
                 color=TEXT if k < 2 else TEXT2, font=MONO if k == 0 else SANS)  # fmt: skip
        y += 0.4

    cw = (W - 2 * MX - 0.6) / 3
    blocks = [
        ("Datasets", [
            ("Own recordings:", "3 guided workspace sessions of about 6 minutes, 1,920 labelled "
             "0.5 s steps; labels from the guided script"),
            ("Validation only:", "UCI HAR smartphone data (CC BY 4.0)"),
            ("Pretrained on:", "COCO (YOLO), AudioSet (AST)"),
        ]),
        ("Fine-tuning", [
            ("No neural network was fine-tuned.", ""),
            ("Trained:", "9 per-sensor logistic-regression evidence models, class-balanced, "
             "each capped at the strength of the rules"),
            ("Calibrated:", "temperature fitted on the other held-out session (0.93–1.27)"),
        ]),
        ("Training time", [
            ("About 33 s", "on the CPU for all evidence models, from cached features"),
            ("About 4 min per session", "to build that cache: one replay of the video and "
             "audio through YOLO and AST on the GPU"),
            ("Evaluation:", "about 1 minute, leave one session out"),
        ]),
    ]  # fmt: skip
    for i, (title, items) in enumerate(blocks):
        bx = MX + i * (cw + 0.3)
        card(s, bx, 4.68, cw, 2.12, title)
        bullets(s, bx + 0.25, 5.2, cw - 0.45, 1.6, items, size=11, gap=4)


def s10_runtime(prs):
    s = new_slide(prs, 10, "AI track checklist  ·  2 of 2",
                  "Tokens, latency, hardware and the pipeline")  # fmt: skip
    lw = 6.55
    card(s, MX, 1.55, lw, 2.55, "Token usage", "Gemma 4 E2B, Ollama's own counts, median of 3")
    head = ["Scenario", "Prompt", "Answer", "Total", "Time"]
    xs = [MX + 0.3, MX + 3.2, MX + 4.05, MX + 4.95, MX + 5.75]
    for h_, x in zip(head, xs, strict=True):
        text(s, x, 2.12, 1.6, 0.3, h_, size=10.5, color=TEXT3)
    rows = [
        ('All sensors: "What is happening?"', "898", "29", "927", "0.38 s"),
        ('Camera failed: "Can you see me?"', "940", "32", "972", "0.39 s"),
        ('Mic failed: "Is anyone talking?"', "1,083", "17", "1,100", "0.33 s"),
    ]
    y = 2.42
    for row in rows:
        line(s, MX + 0.3, y, MX + lw - 0.3, y, color=LINE)
        for k, (val, x) in enumerate(zip(row, xs, strict=True)):
            text(s, x, y + 0.09, 2.9 if k == 0 else 0.9, 0.3, val, size=11,
                 color=TEXT if k == 0 else TEXT2, font=SANS if k == 0 else MONO)  # fmt: skip
        y += 0.4
    text(s, MX + 0.3, 3.64, lw - 0.6, 0.45,
         "In the third case the checker blocked Gemma's \"No one is speaking\" (the microphone "
         "had failed) and Pramana answered \"Cannot tell\" instead.", size=10, color=TEXT3)  # fmt: skip

    card(s, MX, 4.25, lw, 2.55, "End-to-end latency", "measured on the build laptop")
    lat = [
        ("Sensor failure detected", "0.2 s (blackout, blur, dim, noise)"),
        ("Pose, per camera frame", "21–33 ms at 15 fps"),
        ("Sound, per 2 s window", "about 36 ms"),
        ("Facts updated", "every 0.5 s, 0.3 s behind live"),
        ("Spoken question → spoken answer", "≈ 1.3–1.5 s in total"),
    ]
    y = 4.78
    for name, val in lat:
        text(s, MX + 0.3, y, 2.7, 0.3, name, size=11, color=TEXT)
        text(s, MX + 3.05, y, lw - 3.3, 0.3, val, size=11, color=TEXT2, font=MONO)
        y += 0.37
    text(s, MX + 0.3, 6.62 - 0.05, lw - 0.6, 0.25, "Whisper 0.12 s + Gemma 0.4 s + ElevenLabs "
         "0.8 s; failures measured live on Day 1", size=9.5, color=TEXT3)  # fmt: skip

    x2 = MX + lw + 0.3
    rw = W - MX - x2
    card(s, x2, 1.55, rw, 1.55, "GPU and memory")
    bullets(s, x2 + 0.25, 2.1, rw - 0.45, 1.0, [
        ("NVIDIA RTX 5050 Laptop GPU, 8 GB", ""),
        ("3.9–4.2 GB used", "with YOLO, AST, Whisper and Gemma all loaded"),
        ("CPU", "Intel i7-13620H, 24 GB RAM"),
    ], size=11, gap=3)  # fmt: skip

    card(s, x2, 3.25, rw, 1.2, "Embedding / vector DB")
    text(s, x2 + 0.25, 3.75, rw - 0.5, 0.7,
         "None. This is not RAG: the language model receives the current structured facts "
         "directly (about 900–1,100 tokens), so there is nothing to retrieve.", size=11,
         color=TEXT2)  # fmt: skip

    card(s, x2, 4.6, rw, 2.2, "Multimodal and agent pipeline")
    bullets(s, x2 + 0.25, 5.12, rw - 0.45, 1.7, [
        "Camera, microphone and phone → perception → health status per stream",
        "Per-sensor evidence × health × trust → hidden-Markov filter → facts with status",
        "Question (typed or Whisper) + facts → Gemma → claim checker → answer or the facts' "
        "own words → ElevenLabs",
        "Same facts served to other agents over MCP (5 read-only tools)",
    ], size=10.5, gap=3)  # fmt: skip


def s11_close(prs):
    s = new_slide(prs, 11, None, None)
    cx, cy = W / 2, 2.3
    oval(s, cx, cy, 1.5, line=INF, lw=2.0, dash=MSO_LINE_DASH_STYLE.DASH)
    oval(s, cx, cy, 0.5, fill=OBS)
    text(s, MX, 3.35, W - 2 * MX, 0.7, "Pramana", size=36, font=SEMI, align=PP_ALIGN.CENTER)
    text(s, MX, 4.1, W - 2 * MX, 0.5, "AI that knows how it knows", size=18, color=TEXT2,
         align=PP_ALIGN.CENTER)  # fmt: skip
    links = [("Source", "github.com/MS-Shamanth/pramana"),
             ("Demo video", "link in the submission form"),
             ("Try it without sensors", "uv run pramana demo")]  # fmt: skip
    lw = 3.6
    x = (W - 3 * lw - 2 * 0.25) / 2
    for name, val in links:
        rect(s, x, 4.95, lw, 0.85, fill=CARD, line=LINE, r=0.12)
        text(s, x + 0.25, 5.07, lw - 0.5, 0.25, name, size=11, color=TEXT3)
        text(s, x + 0.25, 5.36, lw - 0.5, 0.35, val, size=13, font=MONO, color=TEXT)
        x += lw + 0.25
    text(s, MX, 6.2, W - 2 * MX, 0.6,
         "Built with an AI coding assistant (Kiro); design reviewed with ChatGPT. Third-party "
         "models, data and licences: docs/REQUIREMENTS.md §13. Licensed AGPL-3.0.",
         size=10.5, color=TEXT3, align=PP_ALIGN.CENTER)  # fmt: skip


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-id", default="[add Project ID]")
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    s01_cover(prs, args.project_id)
    s02_problem(prs)
    s03_architecture(prs)
    s04_built(prs)
    s05_ai(prs)
    s06_impact(prs)
    s07_results(prs)
    s08_showcase(prs)
    s09_models(prs)
    s10_runtime(prs)
    s11_close(prs)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(out)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
