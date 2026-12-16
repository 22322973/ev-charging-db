"""Build the editable CMPE344 PowerPoint deck from the presentation outline."""

from pathlib import Path
import re

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[1]
OUTLINE = ROOT / "docs/PRESENTATION_OUTLINE.md"
OUTPUT = ROOT / "reports/EV_Charging_CMPE344_Presentation.pptx"
NAVY = RGBColor.from_string("14243A")
INK = RGBColor.from_string("233853")
MUTED = RGBColor.from_string("50637A")
GREEN = RGBColor.from_string("087854")
MINT = RGBColor.from_string("73E5B0")
WHITE = RGBColor.from_string("FFFFFF")
PAPER = RGBColor.from_string("F3F7F9")
LINE = RGBColor.from_string("D8E3EB")


def rectangle(slide, left, top, width, height, fill, border=None):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    if border:
        shape.line.color.rgb = border
    else:
        shape.line.fill.background()
    return shape


def textbox(slide, content, left, top, width, height, *, size, color, bold=False):
    shape = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    frame = shape.text_frame
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = 0
    frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.text = content
    for paragraph in frame.paragraphs:
        paragraph.font.name = "Aptos"
        paragraph.font.bold = bold
        paragraph.font.size = Pt(size)
        paragraph.font.color.rgb = color
    return shape


def outline():
    sections = OUTLINE.read_text(encoding="utf-8").split("\n## ")[1:]
    for section in sections:
        title, _, remainder = section.partition("\n")
        narrative, _, speaker_notes = remainder.partition("**Speaker notes**")
        items = [line[2:] for line in narrative.splitlines() if line.startswith("- ")]
        resources = dict(re.findall(r"^\*\*(Visual|Figure|Evidence)\*\* `([^`]+)`$", narrative, flags=re.MULTILINE))
        yield title, items, resources, speaker_notes.strip()


def include_image(slide, path, left, top, width, height):
    rectangle(slide, left, top, width, height, WHITE, LINE)
    if not path.is_file():
        textbox(slide, "Figure capture pending", left + 0.3, top + height / 2 - 0.35,
                width - 0.6, 0.7, size=17, color=MUTED)
        return
    with Image.open(path) as image:
        ratio = image.width / image.height
    picture_width = min(width - 0.12, (height - 0.12) * ratio)
    picture_height = picture_width / ratio
    slide.shapes.add_picture(str(path), Inches(left + (width - picture_width) / 2),
                             Inches(top + (height - picture_height) / 2),
                             width=Inches(picture_width), height=Inches(picture_height))


def evidence_summary(path):
    if not path.is_file():
        return "Execution totals pending"
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    for line in reversed(lines):
        result = re.findall(r"\d+ (?:passed|failed|skipped|errors?|xfailed)", line)
        if result:
            return "pytest · " + " · ".join(result)
    return "See the recorded test execution log"


def architecture(slide):
    steps = [
        ("Browser", "Flask templates  ·  Bootstrap  ·  Chart.js"),
        ("Flask", "Authentication  ·  Role checks  ·  Blueprints"),
        ("PyMySQL", "Parameterized statements  ·  Transactions"),
        ("MySQL 8.4", "Nine tables  ·  Views  ·  Stored programs"),
    ]
    for index, (label, detail) in enumerate(steps):
        top = 1.68 + index * 1.31
        rectangle(slide, 5.1, top, 7.54, 0.91, NAVY)
        textbox(slide, label, 5.37, top + 0.08, 2.4, 0.35, size=20, color=MINT, bold=True)
        textbox(slide, detail, 5.37, top + 0.45, 6.97, 0.31, size=15, color=WHITE)
        if index < len(steps) - 1:
            arrow = slide.shapes.add_shape(MSO_SHAPE.DOWN_ARROW, Inches(8.7), Inches(top + 0.96), Inches(0.35), Inches(0.30))
            arrow.fill.solid()
            arrow.fill.fore_color.rgb = GREEN
            arrow.line.fill.background()


def footer(slide, index):
    rectangle(slide, 0.68, 7.01, 11.96, 0.012, LINE)
    textbox(slide, "CIU  /  CMPE344  /  DATABASE MANAGEMENT SYSTEMS II", 0.68, 7.09, 9.5, 0.23,
            size=9, color=MUTED, bold=True)
    textbox(slide, f"{index:02}", 12.02, 7.07, 0.62, 0.28, size=11, color=GREEN, bold=True)


def cover(slide, items):
    rectangle(slide, 0, 0, 13.333, 7.5, NAVY)
    rectangle(slide, 0.72, 0.72, 0.98, 0.07, MINT)
    textbox(slide, "CYPRUS INTERNATIONAL UNIVERSITY", 0.72, 0.88, 8.5, 0.36, size=13, color=MINT, bold=True)
    textbox(slide, "EV Charging\nManagement System", 0.72, 1.49, 11.9, 1.98, size=47, color=WHITE, bold=True)
    textbox(slide, "CMPE344 · Database Management Systems and Programming II", 0.74, 3.63, 11.9, 0.5,
            size=19, color=WHITE)
    textbox(slide, "Prof. Dr. Melike Şah Direkoğlu  ·  December 2026", 0.74, 4.18, 11.8, 0.42,
            size=15, color=MINT)
    for index, item in enumerate(items):
        color = MINT if item.startswith("[") else WHITE
        textbox(slide, item, 0.74, 4.92 + index * 0.34, 11.84, 0.33, size=15, color=color)


def bullet_list(slide, items, *, with_visual, start):
    width = 4.25 if with_visual else 11.96
    height = 0.99 if with_visual else 0.96
    space = 0.13
    for index, item in enumerate(items):
        top = start + index * (height + space)
        rectangle(slide, 0.68, top, width, height, WHITE, LINE)
        rectangle(slide, 0.7, top + 0.17, 0.038, height - 0.34, GREEN)
        size = 17 if with_visual else 21
        label = textbox(slide, item, 0.9, top + 0.075, width - 0.42, height - 0.15, size=size, color=INK)
        if re.fullmatch(r"https://\S+", item):
            run = label.text_frame.paragraphs[0].runs[0]
            run.hyperlink.address = item


def content_slide(slide, title, bullets, resources, index):
    rectangle(slide, 0, 0, 13.333, 7.5, PAPER)
    rectangle(slide, 0.68, 0.55, 0.75, 0.06, GREEN)
    textbox(slide, title, 0.68, 0.72, 11.96, 0.72, size=33, color=NAVY, bold=True)
    visual = resources.get("Visual")
    figure = resources.get("Figure")
    evidence = resources.get("Evidence")
    if figure and (ROOT / figure).is_file():
        include_image(slide, ROOT / figure, 0.68, 1.62, 11.96, 5.19)
    else:
        if evidence:
            textbox(slide, evidence_summary(ROOT / evidence), 0.69, 1.57, 4.2, 0.35, size=13, color=GREEN, bold=True)
        bullet_list(slide, bullets, with_visual=bool(visual or figure), start=2.1 if evidence else 1.68)
        if title == "Application architecture":
            architecture(slide)
        elif visual or figure:
            include_image(slide, ROOT / (visual or figure), 5.1, 1.68, 7.54, 4.98)
    footer(slide, index)


def main():
    deck = Presentation()
    deck.slide_width = Inches(13.333)
    deck.slide_height = Inches(7.5)
    deck.core_properties.title = "EV Charging Management System"
    deck.core_properties.subject = "CMPE344 Database Management Systems and Programming II"
    deck.core_properties.author = "CMPE344 project team"
    deck.core_properties.keywords = "Flask, MySQL, EV charging, CMPE344, CIU"

    for index, (title, items, resources, notes) in enumerate(outline(), start=1):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        if index == 1:
            cover(slide, items)
        else:
            content_slide(slide, title, items, resources, index)
        slide.notes_slide.notes_text_frame.text = notes

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    deck.save(OUTPUT)
    reloaded = Presentation(OUTPUT)
    assert len(reloaded.slides) == len(deck.slides)
    assert all(slide.has_notes_slide for slide in reloaded.slides)
    print(f"Created {OUTPUT.relative_to(ROOT)} with {len(reloaded.slides)} editable slides and speaker notes.")


if __name__ == "__main__":
    main()
