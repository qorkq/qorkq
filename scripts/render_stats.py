"""Render three self-contained profile cards. No network resources in the SVGs."""

from html import escape
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from collect_stats import collect


ART = Path(__file__).with_name("art")
METRICS = (
    ("contributions", "Всего вкладов", "heart"),
    ("commits", "Коммиты", "commit"),
    ("pull_requests", "Pull requests", "pr"),
    ("active_days", "Активные дни", "calendar"),
)
# 5 by 7 digits, stored as binary rows. Only the figures use the pixel font.
DIGITS = (
    (14, 27, 27, 27, 27, 27, 14),
    (4, 12, 28, 12, 12, 12, 30),
    (14, 27, 3, 6, 12, 24, 31),
    (30, 3, 3, 14, 3, 3, 30),
    (2, 6, 14, 22, 31, 6, 6),
    (31, 24, 30, 3, 3, 27, 14),
    (14, 24, 24, 30, 27, 27, 14),
    (31, 3, 6, 6, 12, 12, 12),
    (14, 27, 27, 14, 27, 27, 14),
    (14, 27, 27, 15, 3, 3, 14),
)


def days(n):
    if 11 <= n % 100 <= 14:
        return f"{n} дней"
    suffix = {1: "день", 2: "дня", 3: "дня", 4: "дня"}.get(n % 10, "дней")
    return f"{n} {suffix}"


def artwork(name, x, y, width, height):
    source = (ART / f"{name}.svg").read_text(encoding="utf-8").strip()
    return source.replace("<svg ", f'<svg x="{x}" y="{y}" width="{width}" height="{height}" ', 1)


def text(value, x, y, size, weight=500, fill="#d0cde4", anchor="middle"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}">{escape(value)}</text>')


def counter(value, symbol, cx, cy, limit, small):
    # Keep narrow and large numbers centred with their icon, without clipping.
    number = str(value)
    units = 6 * len(number) - 1
    icon = 30 if small else 34
    gap = 9 if small else 12
    scale = min(3.5 if small else 4, (limit - icon - gap - 12) / units)
    x = round(cx - (icon + gap + scale * units) / 2)
    icon_svg = artwork(symbol, x, cy - icon // 2, icon, icon)
    strokes = []
    for pos, digit in enumerate(number):
        for row, bits in enumerate(DIGITS[int(digit)]):
            for col in range(5):
                if bits & (16 >> col):
                    strokes.append(f"M{6 * pos + col} {row}h1v1h-1z")
    path = "".join(strokes)
    return (icon_svg + f'<g shape-rendering="crispEdges" transform="translate({x + icon + gap} '
            f'{round(cy - scale * 3.5)}) scale({scale:.4f})">'
            f'<path fill="#985076" transform="translate(0 .55)" d="{path}"/>'
            f'<path fill="#fff1d7" d="{path}"/></g>')


def render(values, mode):
    width, height, footer = {
        "wide": (846, 212, 72),
        "medium": (642, 204, 72),
        "mobile": (342, 272, 64),
    }[mode]
    mobile = mode == "mobile"
    compact = mode != "wide"
    columns = 2 if mobile else 4
    padding = 15 if mobile else 24
    column = (width - (12 if mobile else 2 * padding)) / columns
    first = (width - column * (columns - 1)) / 2
    streak = days(values["longest_streak"])
    description = ". ".join(f"{label} — {values[key]}" for key, label, _ in METRICS)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="name details">',
        '<title id="name">Активность на GitHub за последний год</title>',
        f'<desc id="details">{description}. Лучшая серия — {streak}.</desc>',
        f'<defs><clipPath id="frame"><rect width="{width}" height="{height}" rx="10"/></clipPath></defs>',
        '<style>.ember{opacity:.42}@media(prefers-reduced-motion:no-preference){'
        '.ember{animation:glow 2.4s cubic-bezier(.77,0,.175,1) infinite alternate}}'
        '@keyframes glow{0%,55%{opacity:.1}35%,100%{opacity:.86}}</style>',
        '<g clip-path="url(#frame)" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#17162d"/>',
        artwork(mode, 0, height - footer, width, footer),
    ]
    baseline = 29 if mobile else 34
    top_line = 45 if mobile else 54
    size = 17 if mobile else 24
    parts.extend((
        artwork("graph", padding, baseline - size + 2, size, size),
        text("GitHub за год", padding + size + (6 if mobile else 10), baseline,
             14 if mobile else 17, 650, "#fff1da", "start"),
        f'<path stroke="#37334f" d="M{padding} {top_line}.5H{width - padding}"/>',
    ))
    # The streak is a record over the same year, not a claim about today.
    right = width - padding
    value_space = (46 if mobile else 54) + max(0, len(streak) - 5) * (7 if mobile else 8)
    caption_width = 85 if mobile else 106
    flame = 19 if mobile else 24
    parts.extend((
        artwork("flame", right - value_space - caption_width - flame - 4,
                baseline - flame + 4, flame, flame),
        text("Лучшая серия", right - value_space, baseline, 12 if mobile else 14, 500, anchor="end"),
        text(streak, right, baseline, 13 if mobile else 15, 650, "#ffbc83", "end"),
    ))
    for i, (key, label, icon) in enumerate(METRICS):
        row, col = divmod(i, columns)
        cx = round(first + col * column)
        cy = 74 + row * 78 if mobile else (85 if compact else 90)
        parts.append(counter(values[key], icon, cx, cy, column, compact))
        parts.append(text(label, cx, cy + (36 if compact else 39), 14 if compact else 15.5))
        if col:
            parts.append(f'<path stroke="#37334f" d="M{round(cx - column / 2)} {cy - 14}v47"/>')
    parts.append("</g></svg>")
    output = "\n".join(parts) + "\n"
    ET.fromstring(output)
    return output


def main(login, destination):
    values = collect(login)
    print(f"Calendar through {values['as_of']}. " +
          ", ".join(f"{label} {values[key]}" for key, label, _ in METRICS))
    destination.mkdir(parents=True, exist_ok=True)
    for mode in ("wide", "medium", "mobile"):
        name = "stats.svg" if mode == "wide" else f"stats-{mode}.svg"
        (destination / name).write_text(render(values, mode), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
