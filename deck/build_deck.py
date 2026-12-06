"""Fill the Innodata submission template with click-task-factory results.

Keeps each template slide's branded background picture and gradient strip,
replaces the placeholder text with a heading + native shapes/tables/charts.
"""
import copy
import sys

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

SRC, OUT = sys.argv[1], sys.argv[2]

NAVY = RGBColor(0x0B, 0x25, 0x45)
BLUE = RGBColor(0x1F, 0x5F, 0xAD)
ORANGE = RGBColor(0xE0, 0x7A, 0x1F)
LIGHT = RGBColor(0xF1, 0xF4, 0xF9)
LINE = RGBColor(0xD5, 0xDC, 0xE8)
GRAY = RGBColor(0x55, 0x5E, 0x6E)
DARK = RGBColor(0x1A, 0x1F, 0x2B)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GREEN = RGBColor(0x1E, 0x8E, 0x5A)
TERM = RGBColor(0x14, 0x1A, 0x24)
FONT = "Arial"
MONO = "Courier New"

prs = Presentation(SRC)
S = list(prs.slides)


# ------------------------------------------------------------------ helpers
def remove(shape):
    shape._element.getparent().remove(shape._element)


def clear_text_boxes(slide):
    for sh in list(slide.shapes):
        if sh.shape_type == 17:  # TEXT_BOX
            remove(sh)


def _runs(p, parts, size, color, bold, font):
    if isinstance(parts, str):
        parts = [(parts, {})]
    for text, opt in parts:
        r = p.add_run()
        r.text = text
        f = r.font
        f.name = opt.get("font", font)
        f.size = Pt(opt.get("size", size))
        f.bold = opt.get("bold", bold)
        f.italic = opt.get("italic", False)
        f.color.rgb = opt.get("color", color)


def text(slide, x, y, w, h, paras, size=12, color=DARK, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, font=FONT, space_after=3, margin=0.04, name=None, bullets=False):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    tf.vertical_anchor = anchor
    for side in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{side}", Inches(margin))
    if not isinstance(paras, list):
        paras = [paras]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space_after)
        if bullets:
            pPr = p._p.get_or_add_pPr()
            pPr.set("marL", str(Inches(0.16)))
            pPr.set("indent", str(-Inches(0.14)))
            bu = etree.SubElement(pPr, qn("a:buChar"))
            bu.set("char", "•")
        _runs(p, para, size, color, bold, font)
    return tb


def rect(slide, x, y, w, h, fill=LIGHT, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08, name=None,
         line_w=0.75):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        s.name = name
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(line_w)
    s.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    s.text_frame.text = ""
    return s


def shape_text(s, paras, size=12, color=DARK, bold=False, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE,
               font=FONT, margin=0.06):
    tf = s.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for side in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{side}", Inches(margin))
    if not isinstance(paras, list):
        paras = [paras]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(2)
        _runs(p, para, size, color, bold, font)


def badge(slide, x, y, d, label, fill=BLUE, size=12):
    c = rect(slide, x, y, d, d, fill=fill, shape=MSO_SHAPE.OVAL)
    shape_text(c, label, size=size, color=WHITE, bold=True, margin=0)
    return c


def arrow(slide, x1, y1, x2, y2, color=GRAY, width=1.5):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(width)
    ln = c.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("len", "med")
    return c


def heading(slide, title, sub=None):
    text(slide, 0.4, 0.68, 9.2, 0.42, title, size=20, bold=True, color=NAVY, name="Heading", margin=0)
    if sub:
        text(slide, 0.4, 1.08, 9.2, 0.3, sub, size=11, color=GRAY, name="Subheading", margin=0)


def notes(slide, txt):
    slide.notes_slide.notes_text_frame.text = txt


def stat(slide, x, y, w, h, big, label, color=BLUE):
    rect(slide, x, y, w, h, fill=LIGHT)
    text(slide, x + 0.15, y + 0.08, w - 0.3, 0.55, big, size=26, bold=True, color=color, margin=0,
         anchor=MSO_ANCHOR.MIDDLE)
    text(slide, x + 0.15, y + 0.64, w - 0.3, h - 0.7, label, size=10.5, color=GRAY, margin=0)


# =================================================================== slide 1
s = S[0]
FILL = {
    "Team Name": "  Godwin",
    "Team Leader Name": "  Alekh Sachan",
    "Problem Statement": "  Track 1: Coding Task Factory for pallets/click",
}
for sh in s.shapes:
    label = sh.text_frame.text.split(":")[0].strip() if sh.shape_type == 17 else None
    if label in FILL:
        p = sh.text_frame.paragraphs[0]
        r = p.add_run()
        r.text = FILL[label]
        src = p.runs[0].font
        r.font.size = src.size
        r.font.name = src.name
        r.font.bold = False

# =================================================================== slide 2
s = S[1]
clear_text_boxes(s)
heading(s, "Brief about the Idea", "Click Task Factory: an automated pipeline, not hand-written tasks")
text(s, 0.4, 1.5, 4.35, 3.7, [
    [("An end-to-end factory that reads ", {}), ("pallets/click @ 8.5.1", {"bold": True}),
     (" and continuously produces realistic feature-development tasks in Harbor 0.25 format.", {})],
    [("Claude Opus proposes and writes; ", {}), ("deterministic code verifies every step", {"bold": True}),
     (": Docker test runs, regression checks, mutation testing and a clarity review, then Harbor's own "
      "nop/oracle matrix.", {})],
    [("Each task ships an instruction, reference patch, hidden tests, ", {}),
     ("fail_to_pass / pass_to_pass", {"font": MONO, "size": 11}),
     (" lists and a reproducible Docker environment pinned to the base commit.", {})],
], size=13, space_after=10)
stat(s, 5.0, 1.5, 2.2, 1.75, "5 / 5", "tasks pass Harbor: nop = 0.0, oracle = 1.0, lint clean", GREEN)
stat(s, 7.4, 1.5, 2.2, 1.75, "295", "hidden feature tests (20–110 per task)")
stat(s, 5.0, 3.45, 2.2, 1.75, "2,434", "existing click tests kept green as regression guard")
stat(s, 7.4, 3.45, 2.2, 1.75, "100%", "byte-identical rebuild in replay mode (no model calls)", ORANGE)
notes(s, "Main message: a factory that produces validated, diverse Harbor tasks automatically and reproducibly.")

# =================================================================== slide 3
s = S[2]
clear_text_boxes(s)
heading(s, "Opportunity", "Why this approach beats hand-crafted or naive LLM-generated benchmarks")
cols = [
    ("How is it different?", BLUE, [
        "LLM writes; code verifies. Every task must pass mechanical gates, not a model's self-assessment",
        "Novelty checked by grep against the base commit and upstream main",
        "Diversity enforced: 10-category taxonomy and a similarity cap",
    ]),
    ("How does it solve the problem?", NAVY, [
        "Feature tests must fail at base and pass with the solution, in the pinned image",
        "A repair loop feeds exact failures back to the model (2 of 5 tasks self-healed)",
        "Mutation testing forces tests to catch broken implementations",
    ]),
    ("USP", ORANGE, [
        "Tamper-proof grading: hidden tests run in a separate verifier container",
        "Record/replay: judges rebuild every task byte-for-byte with no API key",
        "~$1.74 of model time per validated task",
    ]),
]
for i, (title, color, items) in enumerate(cols):
    x = 0.4 + i * 3.1
    rect(s, x, 1.5, 2.9, 3.75, fill=LIGHT)
    badge(s, x + 0.2, 1.68, 0.42, str(i + 1), fill=color, size=14)
    text(s, x + 0.72, 1.66, 2.1, 0.5, title, size=13, bold=True, color=NAVY, anchor=MSO_ANCHOR.MIDDLE, margin=0)
    text(s, x + 0.2, 2.3, 2.55, 2.9, items, size=11.5, bullets=True, space_after=8)

# =================================================================== slide 4
s = S[3]
clear_text_boxes(s)
heading(s, "List of features offered by the solution")
feats = [
    ("Diverse ideation", "API map from the AST plus a 10-category taxonomy. 12 candidates per round, deduplicated against all existing tasks"),
    ("Upstream novelty gate", "Every new identifier is git-grepped at base and on origin/main. Duplicates are rejected"),
    ("Self-healing build loop", "Implement → validate in Docker → repair with exact failures (up to 3 rounds)"),
    ("Mutation-tested tests", "Hunk reverts and operator flips. Survivors are sent back to strengthen the tests (63/80 caught)"),
    ("Clarity-reviewed instructions", "A second model audits instruction vs. hidden tests for anything unspecified"),
    ("Reproducible and tamper-proof", "Record/replay LLM cache, pinned image digest, separate verifier, harbor lint clean"),
]
for i, (t, d) in enumerate(feats):
    col, row = i % 2, i // 2
    x, y = 0.4 + col * 4.65, 1.3 + row * 1.33
    rect(s, x, y, 4.45, 1.18, fill=LIGHT)
    badge(s, x + 0.18, y + 0.36, 0.46, str(i + 1), fill=[BLUE, NAVY, ORANGE][i % 3], size=14)
    text(s, x + 0.8, y + 0.1, 3.5, 0.32, t, size=13, bold=True, color=NAVY, margin=0)
    text(s, x + 0.8, y + 0.42, 3.55, 0.72, d, size=10.5, color=GRAY, margin=0)

# =================================================================== slide 5
s = S[4]
clear_text_boxes(s)
heading(s, "Process flow", "Every arrow is gated by an automated check; failures loop back with evidence")
steps = [
    ("Baseline", "Verify tag → hash; full suite in pinned image", "2434 pass"),
    ("Ideate", "LLM: 12 features across 10 categories", "schema check"),
    ("Select", "Novelty grep and diversity selection", "novel, distinct"),
    ("Build", "Implement → validate → repair ↺ → mutate ↺", "F2P fail→pass, no regressions"),
    ("Author", "Instruction + clarity review", "no spec gaps"),
    ("Package + Harbor", "Harbor 0.25 task dir; nop/oracle runs", "0.0 / 1.0"),
]
bw, gap, y0 = 1.38, 0.17, 1.65
for i, (t, d, gate) in enumerate(steps):
    x = 0.4 + i * (bw + gap)
    fill = ORANGE if t == "Build" else NAVY
    b = rect(s, x, y0, bw, 0.62, fill=fill)
    shape_text(b, t, size=12, color=WHITE, bold=True)
    text(s, x, y0 + 0.72, bw, 1.0, d, size=10.5, color=DARK, align=PP_ALIGN.CENTER, margin=0.02)
    g = rect(s, x + 0.08, y0 + 1.78, bw - 0.16, 0.5, fill=WHITE, line=GREEN, line_w=1)
    shape_text(g, "✓ " + gate, size=9.5, color=GREEN, bold=True, margin=0.03)
    if i < len(steps) - 1:
        arrow(s, x + bw + 0.02, y0 + 0.31, x + bw + gap - 0.02, y0 + 0.31)
rect(s, 0.4, 4.2, 9.2, 0.9, fill=LIGHT)
text(s, 0.6, 4.28, 8.8, 0.78, [
    [("Build loop in detail: ", {"bold": True, "color": NAVY}),
     ("model writes SPEC + SEARCH/REPLACE patch + test module → full suite with solution (all feature tests pass, "
      "2434 regressions green) → feature tests on untouched base (all must fail) → flakiness re-run → mutation "
      "score ≥ 0.6. Any failure sends the exact node IDs and pytest output back to the model.", {})],
], size=11)

# =================================================================== slide 6
s = S[5]
clear_text_boxes(s)
heading(s, "Wireframes / mock of the solution", "A CLI-first tool; outputs are inspectable folders and reports")
term = rect(s, 0.4, 1.5, 5.3, 3.75, fill=TERM, radius=0.04)
for k, c in enumerate([RGBColor(0xFF, 0x5F, 0x57), RGBColor(0xFE, 0xBC, 0x2E), RGBColor(0x28, 0xC8, 0x40)]):
    rect(s, 0.58 + k * 0.2, 1.62, 0.12, 0.12, fill=c, shape=MSO_SHAPE.OVAL)
log = [
    ("$ python -m factory run", WHITE),
    ("baseline: 2434 passed, 24 skipped", RGBColor(0x9F, 0xB3, 0xC8)),
    ("ideation produced 12 candidates", RGBColor(0x9F, 0xB3, 0xC8)),
    ("selected: byte-size-param-type, option-…", RGBColor(0x9F, 0xB3, 0xC8)),
    ("[option-conflicts-with] repair 1: regression", RGBColor(0xF5, 0xB8, 0x5C)),
    ("mutation: 14/16 killed (score 0.88)", RGBColor(0x9F, 0xB3, 0xC8)),
    ("built 5/5 tasks", RGBColor(0x7E, 0xD9, 0x9B)),
    ("harbor nop:    reward=0.0  PASS", RGBColor(0x7E, 0xD9, 0x9B)),
    ("harbor oracle: reward=1.0  PASS", RGBColor(0x7E, 0xD9, 0x9B)),
    ("$ python -m factory run --backend replay", WHITE),
]
text(s, 0.6, 1.88, 5.0, 3.3, [[(t, {"color": c})] for t, c in log], size=10, font=MONO, space_after=2)
rect(s, 5.95, 1.5, 3.65, 3.75, fill=LIGHT)
text(s, 6.12, 1.6, 3.4, 0.32, "Generated task package", size=12, bold=True, color=NAVY, margin=0)
tree = ["click-option-conflicts-with/", "├ instruction.md", "├ task.toml  (base_commit)", "├ environment/Dockerfile",
        "├ solution/", "│  ├ solve.sh", "│  └ solution.patch", "└ tests/", "   ├ Dockerfile (verifier)",
        "   ├ test.sh · grader.py", "   ├ fail_to_pass.json", "   ├ pass_to_pass.json", "   └ feature/test_*.py"]
text(s, 6.12, 1.98, 3.45, 3.2, [[(t, {})] for t in tree], size=10, font=MONO, space_after=1, color=DARK)

# =================================================================== slide 7
s = S[6]
clear_text_boxes(s)
heading(s, "Architecture of the solution")
# left: factory host
rect(s, 0.4, 1.25, 4.6, 4.05, fill=LIGHT)
text(s, 0.55, 1.3, 4.3, 0.3, "Factory (Python, host)", size=12, bold=True, color=NAVY, margin=0)
mods = [
    ("LLM layer", "claude-cli · anthropic · replay\nrecord/replay cache", 0.55, 1.68),
    ("Repo", "clone · verify hash\nworktrees · API map", 2.8, 1.68),
    ("Generator", "implement · repair\ninstruction · review", 0.55, 2.68),
    ("Docker runner", "pytest in pinned image\nper-node outcomes", 2.8, 2.68),
    ("Mutation tester", "hunk reverts\noperator mutants", 0.55, 3.68),
    ("Packager + report", "Harbor task dirs\nevidence", 2.8, 3.68),
]
for t, d, x, y in mods:
    b = rect(s, x, y, 2.05, 0.82, fill=WHITE, line=LINE)
    shape_text(b, [[(t, {"bold": True, "color": NAVY, "size": 11})], [(d, {"size": 9, "color": GRAY})]],
               anchor=MSO_ANCHOR.MIDDLE)
text(s, 0.55, 4.6, 4.3, 0.6, "Claude Opus via Claude Code CLI (headless, tools disabled), or the Anthropic API",
     size=9.5, color=GRAY, margin=0)
# right: harbor trial
rect(s, 5.3, 1.25, 4.3, 4.05, fill=LIGHT)
text(s, 5.45, 1.3, 4.0, 0.3, "Harbor 0.25 trial (Docker)", size=12, bold=True, color=NAVY, margin=0)
a = rect(s, 5.5, 1.75, 3.9, 0.95, fill=NAVY)
shape_text(a, [[("Agent container  ", {"bold": True, "size": 11, "color": WHITE})],
               [("environment/Dockerfile · non-root user · /app at base_commit · sees only instruction.md",
                 {"size": 9, "color": WHITE})]])
v = rect(s, 5.5, 3.25, 3.9, 1.3, fill=ORANGE)
shape_text(v, [[("Separate verifier container", {"bold": True, "size": 11, "color": WHITE})],
               [("clean checkout + hidden tests baked in · agent's /app/src overlaid · grader.py runs 2434 "
                 "regressions + feature tests → reward.txt", {"size": 9, "color": WHITE})]])
arrow(s, 7.45, 2.72, 7.45, 3.22, color=NAVY, width=2)
text(s, 7.55, 2.8, 1.9, 0.35, "artifact: /app/src only", size=9, color=GRAY, margin=0)
text(s, 5.5, 4.65, 3.9, 0.55, "Agent cannot read, edit or delete the tests, grader or reward file",
     size=9.5, color=GRAY, margin=0)
arrow(s, 4.9, 2.22, 5.48, 2.22, color=GRAY, width=1.5)

# =================================================================== slide 8
s = S[7]
clear_text_boxes(s)
heading(s, "Technologies used in the solution")
tech = [
    ("AI models", BLUE, ["Claude Opus 5.5 for every generation stage", "Claude Code CLI, headless (claude -p)",
                         "Anthropic API backend (optional)"]),
    ("Pipeline", NAVY, ["Python 3.12 · argparse · ast", "git worktrees · git grep", "ThreadPool parallel builds"]),
    ("Execution and grading", ORANGE, ["Harbor 0.25.0 (nop · oracle · lint)", "Docker, python:3.12-slim @sha256",
                                       "pytest 9.0.2 + custom collector plugin"]),
    ("Target repository", GREEN, ["pallets/click, tag 8.5.1", "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
                                  "BSD-3-Clause"]),
]
for i, (t, c, items) in enumerate(tech):
    x = 0.4 + i * 2.33
    hdr = rect(s, x, 1.3, 2.18, 0.5, fill=c)
    shape_text(hdr, t, size=12, color=WHITE, bold=True)
    rect(s, x, 1.85, 2.18, 2.45, fill=LIGHT)
    for k, it in enumerate(items):
        size = 8.5 if it.startswith("cf19") else 11
        text(s, x + 0.12, 2.0 + k * 0.75, 1.95, 0.7, it, size=size, color=DARK, margin=0,
             font=MONO if it.startswith("cf19") else FONT)

strip = rect(s, 0.4, 4.5, 9.2, 0.75, fill=WHITE, line=LINE)
shape_text(strip, [[("Everything pinned for repeatability: ", {"bold": True, "color": NAVY}),
                    ("base image by sha256 digest · pytest 9.0.2 from click's uv.lock · commit fetched by hash and "
                     "asserted in the Dockerfile · every model response cached for replay", {"color": DARK})]],
           size=11, align=PP_ALIGN.LEFT, margin=0.15)

# =================================================================== slide 9
s = S[8]
clear_text_boxes(s)
heading(s, "Implementation cost", "Measured from the recorded model calls for the 5 shipped tasks")
stat(s, 0.4, 1.5, 2.15, 1.15, "$8.72", "total model cost at list price (subscription-covered)", ORANGE)
stat(s, 2.7, 1.5, 2.15, 1.15, "$1.74", "per validated task")
stat(s, 0.4, 2.85, 2.15, 1.15, "19", "model calls in total")
stat(s, 2.7, 2.85, 2.15, 1.15, "$0", "to reproduce (replay mode)", GREEN)
text(s, 0.4, 4.2, 4.45, 1.0, "Compute: one laptop with Docker Desktop. Each task builds in 7–21 min and each Harbor check "
     "takes about 1.5 min. Tasks build 3 in parallel.", size=10.5, color=GRAY, margin=0)
cd = CategoryChartData()
cd.categories = ["Implement", "Repair", "Ideate", "Instruction", "Review"]
cd.add_series("Cost (USD)", (4.52, 2.21, 0.69, 0.70, 0.61))
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(5.1), Inches(1.4), Inches(4.5), Inches(3.85), cd)
ch = gf.chart
ch.has_legend = False
ch.has_title = True
ch.chart_title.text_frame.text = "Model cost by pipeline stage (USD)"
tp = ch.chart_title.text_frame.paragraphs[0]
tp.runs[0].font.size = Pt(12)
tp.runs[0].font.bold = True
tp.runs[0].font.color.rgb = NAVY
tp.runs[0].font.name = FONT
plot = ch.plots[0]
plot.gap_width = 60
plot.has_data_labels = True
dl = plot.data_labels
dl.number_format = '"$"0.00'
dl.number_format_is_linked = False
dl.position = XL_LABEL_POSITION.OUTSIDE_END
dl.font.size = Pt(10)
dl.font.color.rgb = DARK
dl.font.name = FONT
ser = plot.series[0]
ser.format.fill.solid()
ser.format.fill.fore_color.rgb = BLUE
ca = ch.category_axis
ca.reverse_order = True
ca.tick_labels.font.size = Pt(10)
ca.tick_labels.font.color.rgb = GRAY
ca.tick_labels.font.name = FONT
ca.format.line.color.rgb = LINE
va = ch.value_axis
va.visible = False
va.has_major_gridlines = False
va.maximum_scale = 5.5

# =================================================================== slide 10
s = S[9]
clear_text_boxes(s)
heading(s, "Results against hackathon requirements", "Validation matrix from output/evidence/REPORT.md")
rows = [
    ("Task", "Category", "Feature tests", "Mutants caught", "nop", "oracle"),
    ("byte-size-param-type", "param-types", "110", "13/16", "0.0", "1.0"),
    ("completion-matching-modes", "shell-completion", "49", "10/16", "0.0", "1.0"),
    ("option-conflicts-with", "option-semantics", "34", "14/16", "0.0", "1.0"),
    ("option-help-sections", "help-formatting", "20", "13/16", "0.0", "1.0"),
    ("usage-error-exit-code", "errors-exit", "82", "13/16", "0.0", "1.0"),
]
widths = [2.15, 1.45, 0.95, 1.0, 0.5, 0.6]
tbl = s.shapes.add_table(len(rows), len(widths), Inches(0.4), Inches(1.5), Inches(sum(widths)),
                         Inches(0.36 * len(rows))).table
for j, wdt in enumerate(widths):
    tbl.columns[j].width = Inches(wdt)
for i, row in enumerate(rows):
    tbl.rows[i].height = Inches(0.36)
    for j, val in enumerate(row):
        cell = tbl.cell(i, j)
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY if i == 0 else (LIGHT if i % 2 else WHITE)
        cell.margin_left = cell.margin_right = Inches(0.06)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf = cell.text_frame
        tf.paragraphs[0].text = ""
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT if j < 2 else PP_ALIGN.CENTER
        r = p.add_run()
        r.text = val
        r.font.name = MONO if (i > 0 and j == 0) else FONT
        r.font.size = Pt(9.5 if j == 0 and i > 0 else 10)
        r.font.bold = i == 0 or (i > 0 and j >= 4)
        r.font.color.rgb = WHITE if i == 0 else (GREEN if j >= 4 else DARK)
rect(s, 7.25, 1.5, 2.35, 3.75, fill=LIGHT)
text(s, 7.4, 1.58, 2.1, 0.3, "Deliverables", size=12, bold=True, color=NAVY, margin=0)
dels = ["Runnable source + README", "5 task packages tied to base_commit", "Evidence: logs, metrics, failures, mutation tests",
        "Replay: byte-identical rebuild", "TECHNICAL.md design doc", "Walkthrough demo video"]
text(s, 7.4, 1.95, 2.12, 3.2, [[("✓ ", {"color": GREEN, "bold": True}), (d, {})] for d in dels], size=10.5,
     space_after=6, margin=0)
text(s, 0.4, 3.82, 6.6, 1.4, [
    [("All tasks: ", {"bold": True, "color": NAVY}),
     ("2,434 pass_to_pass regression tests · harbor lint clean · feature work only (no bug fixes) · "
      "features confirmed absent upstream · base_commit cf19179e…3b6fb1 recorded in task.toml.", {})],
    [("Failure handling: ", {"bold": True, "color": NAVY}),
     ("2 tasks broke existing tests on the first attempt and were fixed automatically by the repair loop. "
      "A Windows encoding crash in the Harbor CLI wrapper was fixed in the pipeline, not in the outputs.", {})],
], size=10.5, space_after=6, margin=0)

prs.save(OUT)
print("saved", OUT)
