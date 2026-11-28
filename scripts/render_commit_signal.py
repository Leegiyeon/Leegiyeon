"""Render the profile GIF with Pillow 10.1 or newer from a Git snapshot.

From the repository root, run:
    python3 scripts/render_commit_signal.py --year 2026 b494e20
"""

import argparse
import subprocess
from collections import Counter
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "assets" / "commit-signal.gif"
SIZE = (840, 184)
BACKGROUND = "#081813"
PANEL = "#0D231C"
BORDER = "#21483B"
GRID = "#18382E"
MUTED = "#8EB9AB"
INK = "#E8FFF5"
TEAL = "#5EEAD4"
TILE = "#2DD4BF"

GLYPH = (
    ".####.",
    "##...#",
    "##....",
    "##.###",
    "##...#",
    "##...#",
    ".####.",
)
PIXELS = [
    (column, row)
    for row, line in enumerate(GLYPH)
    for column, cell in enumerate(line)
    if cell == "#"
]


def commit_days(revision, year):
    history = subprocess.check_output(
        ["git", "log", "--format=%aI", revision, "--"], cwd=ROOT, text=True
    )
    dates = [date.fromisoformat(value[:10]) for value in history.splitlines()]
    return sorted(Counter(day for day in dates if day.year == year).items())


def draw_frame(year, events, total, seen, x, active_day, pulse=False):
    image = Image.new("RGB", SIZE, BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, 839, 183), radius=14, outline=BORDER, width=2)
    draw.rounded_rectangle((624, 20, 818, 163), radius=9, fill=PANEL, outline=BORDER)

    draw.text((28, 21), "GIYEON'S COMMIT SIGNAL", font=TITLE, fill=INK)
    draw.text((29, 51), f"{year}  /  LEEGIYEON PROFILE REPOSITORY", font=SMALL, fill=MUTED)

    for dot_x in range(29, 605, 12):
        for dot_y in range(82, 133, 12):
            draw.rectangle((dot_x, dot_y, dot_x + 1, dot_y + 1), fill=GRID)

    draw.line((34, 111, 599, 111), fill=BORDER, width=2)
    draw.line((34, 111, x, 111), fill="#1B7969", width=2)
    label_positions = [-100, -100]
    pending = seen
    for day, count, position in events:
        revealed = min(count, pending)
        pending -= revealed
        for index in range(min(revealed, 4)):
            top = 103 - index * 7
            draw.rounded_rectangle((position - 2, top, position + 2, top + 4), 1, fill=TILE)
        for row, previous in enumerate(label_positions):
            if position - previous >= 48:
                draw.text((position, 125 + row * 13), day.strftime("%m/%d"), font=SMALL, fill=MUTED, anchor="mt")
                label_positions[row] = position
                break

    radius = 6 if pulse else 3
    if pulse:
        draw.ellipse((x - 10, 101, x + 10, 121), outline=TILE)
    draw.ellipse((x - radius, 111 - radius, x + radius, 111 + radius), fill=TEAL)

    stamp = active_day.isoformat() if active_day else "READY"
    draw.text((29, 154), stamp, font=SMALL, fill=TEAL)
    draw.text((599, 154), f"{seen:02d} / {total:02d} COMMITS", font=SMALL, fill=MUTED, anchor="ra")

    for index, (column, row) in enumerate(PIXELS):
        left = 686 + column * 12
        top = 40 + row * 12
        color = TILE if index * total < seen * len(PIXELS) else GRID
        draw.rounded_rectangle((left, top, left + 9, top + 9), radius=2, fill=color)
    draw.text((721, 137), "LEE GIYEON", font=SMALL, fill=TEAL if seen == total else MUTED, anchor="mt")
    return image


def render(year, days):
    start = date(year, 1, 1)
    span = (days[-1][0] - start).days + 1
    events = [(day, count, 65 + round(500 * ((day - start).days + 1) / span)) for day, count in days]
    total = sum(count for _, count, _ in events)
    frames = []
    durations = []
    seen, x, active_day = 0, 34, None

    def add(duration, pulse=False):
        frames.append(draw_frame(year, events, total, seen, x, active_day, pulse))
        durations.append(duration)

    add(350)
    travel_time = 2600 / len(events)
    for day, count, position in events:
        start_x = x
        for step in range(1, 11):
            x = round(start_x + (position - start_x) * step / 10)
            add(round(travel_time / 100) * 10)
        active_day = day
        for _ in range(count):
            seen += 1
            add(140, pulse=True)
            add(160)

    add(1850)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(OUTPUT, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)


def load_font(size):
    for font in ("/System/Library/Fonts/Menlo.ttc", "DejaVuSansMono.ttf"):
        try:
            return ImageFont.truetype(font, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("revision", help="Git revision to use as the snapshot endpoint")
    args = parser.parse_args()
    days = commit_days(args.revision, args.year)
    if not days:
        parser.error(f"no commits found for {args.year} at {args.revision}")
    TITLE = load_font(21)
    SMALL = load_font(13)
    render(args.year, days)
