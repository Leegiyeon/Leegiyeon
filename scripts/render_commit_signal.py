"""Render the profile GIF from daily counts across owned GitHub repositories.

Install Pillow 11.3.0 and set COMMIT_SIGNAL_TOKEN to a GitHub token with
read access to all of the account's repositories, then run this script.
"""

import argparse
import json
import os
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "assets" / "commit-signal.gif"
SEOUL = timezone(timedelta(hours=9))
GITHUB_API = "https://api.github.com"
TIMELINE_START, TIMELINE_END = 34, 599
MONTH_LABELS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
SIZE = (840, 184)
BACKGROUND = "#081813"
PANEL = "#0D231C"
BORDER = "#21483B"
GRID = "#18382E"
MUTED = "#8EB9AB"
INK = "#E8FFF5"
TEAL = "#5EEAD4"
TILE = "#2DD4BF"
TITLE = ImageFont.load_default(size=21)
SMALL = ImageFont.load_default(size=13)

RELAY_PATTERN = (
    "####........",
    "....#.......",
    ".....#......",
    "......######",
    ".....#......",
    "....#.......",
    "####........",
)
RELAY_PIXELS = [
    (column, row)
    for row, line in enumerate(RELAY_PATTERN)
    for column, cell in enumerate(line)
    if cell == "#"
]


def github_pages(token, path, **params):
    url = f"{GITHUB_API}{path}?{urlencode(params)}"
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    while url:
        if urlparse(url).netloc != "api.github.com" or not url.startswith(f"{GITHUB_API}/"):
            raise RuntimeError("Unexpected GitHub pagination URL")
        with urlopen(Request(url, headers=headers), timeout=30) as response:
            yield from json.load(response)
            links = response.headers.get("Link", "").split(",")
            url = next(
                (link.split(";", 1)[0].strip(" <>") for link in links if 'rel="next"' in link),
                None,
            )


def commit_days(token, owner, year):
    repositories = list(github_pages(token, "/user/repos", affiliation="owner", per_page=100))
    owner_login = owner.casefold()
    repositories = [repo for repo in repositories if repo["owner"]["login"].casefold() == owner_login]
    if not repositories:
        raise RuntimeError("Token cannot list the requested owner's repositories")
    if not any(repo["private"] for repo in repositories):
        raise RuntimeError("Token cannot see any owned private repositories. Check repository access.")

    start = datetime(year, 1, 1, tzinfo=SEOUL)
    end = min(datetime(year + 1, 1, 1, tzinfo=SEOUL), datetime.now(SEOUL))
    seen = set()
    counts = Counter()
    for repo in repositories:
        try:
            commits = github_pages(
                token, f"/repos/{repo['full_name']}/commits", per_page=100,
                since=start.astimezone(timezone.utc).isoformat(),
                until=end.astimezone(timezone.utc).isoformat(),
            )
            for commit in commits:
                # Checking each commit's linked account avoids gaps in GitHub's author filter.
                author = commit.get("author") or {}
                if author.get("login", "").casefold() != owner_login:
                    continue
                timestamp = commit["commit"]["author"]["date"].replace("Z", "+00:00")
                authored = datetime.fromisoformat(timestamp).astimezone(SEOUL)
                if start <= authored < end and commit["sha"] not in seen:
                    seen.add(commit["sha"])
                    counts[authored.date()] += 1
        except HTTPError as error:
            if error.code != 409:  # GitHub returns 409 for empty repositories.
                raise
    print(f"Aggregated {sum(counts.values())} commits.")
    return sorted(counts.items())


def draw_frame(year, events, month_ticks, total, seen, x, active_day, pulse=False):
    image = Image.new("RGB", SIZE, BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((624, 20, 818, 163), radius=9, fill=PANEL, outline=BORDER)

    draw.text((28, 21), "GIYEON'S COMMIT SIGNAL", font=TITLE, fill=INK)
    draw.text((29, 51), f"{year}  /  ALL OWNED REPOSITORIES", font=SMALL, fill=MUTED)

    for dot_x in range(29, 605, 12):
        for dot_y in range(82, 133, 12):
            draw.rectangle((dot_x, dot_y, dot_x + 1, dot_y + 1), fill=GRID)

    draw.line((TIMELINE_START, 111, TIMELINE_END, 111), fill=BORDER, width=2)
    draw.line((TIMELINE_START, 111, x, 111), fill="#1B7969", width=2)
    for month, position in month_ticks:
        draw.line((position, 112, position, 117), fill=BORDER)
        draw.text((position, 125), month, font=SMALL, fill=MUTED, anchor="mt")
    for _, count, position in events:
        color = TILE if position <= x else BORDER
        for index in range(min(count.bit_length(), 6)):
            top = 104 - index * 5
            draw.rectangle((position, top, position + 1, top + 2), fill=color)

    radius = 6 if pulse else 3
    if pulse:
        draw.ellipse((x - 10, 101, x + 10, 121), outline=TILE)
    draw.ellipse((x - radius, 111 - radius, x + radius, 111 + radius), fill=TEAL)

    stamp = active_day.isoformat() if active_day else "READY" if total else "NO COMMITS YET"
    draw.text((29, 154), stamp, font=SMALL, fill=TEAL)
    draw.text((599, 154), f"{seen:02d} / {total:02d} COMMITS", font=SMALL, fill=MUTED, anchor="ra")

    lit_columns = seen * len(RELAY_PATTERN[0]) // total if total else 0
    for column, row in RELAY_PIXELS:
        left = 662 + column * 10
        top = 48 + row * 10
        color = GRID
        if column < lit_columns:
            color = TEAL if pulse and column == lit_columns - 1 else TILE
        draw.rectangle((left, top, left + 7, top + 7), fill=color)
    draw.text((721, 137), "SIGNAL RELAY", font=SMALL, fill=TEAL if total and seen == total else MUTED, anchor="mt")
    return image


def render(year, days):
    start = date(year, 1, 1)
    span = (date(year + 1, 1, 1) - start).days

    def day_position(day):
        return TIMELINE_START + round((TIMELINE_END - TIMELINE_START) * (day - start).days / span)

    events = [(day, count, day_position(day)) for day, count in days]
    month_ticks = [(label, day_position(date(year, month, 1))) for month, label in enumerate(MONTH_LABELS, 1)]
    total = sum(count for _, count in days)
    frames, durations = [], []
    seen, cursor, active_day = 0, 0, None

    for step in range(61 if total else 1):
        x = TIMELINE_START + round((TIMELINE_END - TIMELINE_START) * step / 60)
        previous = seen
        while cursor < len(events) and events[cursor][2] <= x:
            active_day, count, _ = events[cursor]
            seen += count
            cursor += 1
        frames.append(draw_frame(year, events, month_ticks, total, seen, x, active_day, pulse=seen > previous))
        durations.append(70)
    frames.append(draw_frame(year, events, month_ticks, total, seen, x, active_day))
    durations[0] = 350
    durations.append(1550)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(OUTPUT, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, default=datetime.now(SEOUL).year)
    parser.add_argument("--owner", default="Leegiyeon")
    parser.add_argument("--snapshot", type=Path, help="Render a JSON mapping of ISO dates to daily counts")
    args = parser.parse_args()
    try:
        if args.snapshot:
            entries = json.loads(args.snapshot.read_text())
            days = sorted((date.fromisoformat(day), count) for day, count in entries.items())
            if any(day.year != args.year or type(count) is not int or count <= 0 for day, count in days):
                parser.error("Snapshot must contain positive daily counts for the requested year")
        else:
            token = os.environ.get("COMMIT_SIGNAL_TOKEN")
            if not token:
                parser.error("Set COMMIT_SIGNAL_TOKEN with read access to all owned repositories")
            days = commit_days(token, args.owner, args.year)
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"Commit Signal: {error}\n")
    render(args.year, days)
