#!/usr/bin/env python3
"""Simple JSON-editor style GitHub card (business-card look).

Usage:
    GITHUB_LOGIN=yourname python3 simple_card_gen.py

Environment:
    GITHUB_LOGIN   GitHub username (default below)
    GITHUB_TOKEN   optional, only raises the API rate limit
    OUT_PATH       output SVG path (default: assets/simple_card.svg)

On failure: unknown user exits with code 1; rate limit or network problems keep
the existing SVG untouched (a placeholder is written only if none exists yet).
"""

import json
import os
import re
import sys
from xml.sax.saxutils import escape as xml_escape

import requests

LOGIN = os.environ.get("GITHUB_LOGIN", "kali")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT_PATH = os.environ.get("OUT_PATH", "assets/profile_card.svg")

# Quick edit block. Empty values fall back to live GitHub data.
CARD = {
    "file_name": "profile_card.json",
    "display_name": "",
    "title": "",
    "github_url": "",
    "website": "",
    "contact": "https://t.me/pangeran1337",
    "fields": ["name", "title", "github", "website", "contact"],  # order and subset shown
    "animate": True,  # staggered code reveal and blinking cursor
}

COLORS = {
    "bg": "#000000",
    "titlebar": "#161d21",
    "border": "#2a3338",
    "icon": "#8a959b",
    "title": "#E8ECEE",
    "text": "#E8ECEE",
    "gutter": "#657786",
    "brace": "#9AA5AB",
    "key": "#82AAFF",      # biru lembut
    "string": "#A6E3A1",   # mint
    "number": "#CBA6F7",   # ungu
}

# Layout
WIDTH = 640
TITLE_H = 56
TOOL_H = 40
HEAD_H = 46
CODE_TOP = TITLE_H + TOOL_H + HEAD_H
GUTTER_X = 44  # right edge of line numbers
CODE_X = 64
LINE_H = 34
BASELINE = 24
PAD_TOP = 8
PAD_BOTTOM = 22
CHAR_W = 12.0  # one monospace column at 20px
COLS = int((WIDTH - CODE_X - 24) / CHAR_W)
INDENT = "  "


class FetchError(Exception):
    pass


class UserNotFound(FetchError):
    pass


def fetch_profile(login, token):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "simple-card-generator"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.get(f"https://api.github.com/users/{login}", headers=headers, timeout=15)
    except requests.RequestException as error:
        raise FetchError(f"network error: {error}") from error
    if response.status_code == 404:
        raise UserNotFound(f"GitHub user {login!r} not found (check GITHUB_LOGIN)")
    if response.status_code >= 400:
        raise FetchError(f"HTTP {response.status_code} from GitHub API")
    user = response.json()
    return {
        "name": user.get("name") or login,
        "title": user.get("bio") or "GitHub developer",
        "github": user.get("html_url") or f"https://github.com/{login}",
        "website": user.get("blog") or "",
    }


def placeholder_profile(login):
    return {"name": login, "title": "GitHub developer", "github": f"https://github.com/{login}", "website": ""}


def wrap_text(text, limit, max_lines=2):
    """Greedy word wrap of an already JSON-escaped string; last line gets '...' if cut."""
    lines, current = [], ""
    for word in text.split(" "):
        while len(word) > limit:  # a single very long word (URLs)
            if current:
                lines.append(current)
                current = ""
            lines.append(word[:limit])
            word = word[limit:]
        candidate = f"{current} {word}" if current else word
        if len(candidate) <= limit:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][: limit - 3].rstrip() + "..."
    return lines or [""]


def build_rows(profile):
    """Rows of (line_number_or_None, tokens). Wrapped continuation rows have no number."""
    keys = [key for key in CARD["fields"] if profile.get(key)]
    rows = [(1, [("{", "brace")])]
    number = 2
    for index, key in enumerate(keys):
        comma = "," if index < len(keys) - 1 else ""
        escaped = json.dumps(re.sub(r"\s+", " ", str(profile[key])).strip(), ensure_ascii=False)[1:-1]
        key_part = f'{INDENT}"{key}": '
        # reserve 3 columns on every line: opening or closing quote plus comma
        first_limit = COLS - len(key_part) - 3
        cont_limit = COLS - len(INDENT) - 3
        parts = wrap_text(escaped, min(first_limit, cont_limit)) if first_limit < len(escaped) else [escaped]
        first = [(INDENT, "text"), (f'"{key}"', "key"), (": ", "brace")]
        if len(parts) == 1:
            rows.append((number, first + [(f'"{parts[0]}"', "string"), (comma, "brace")]))
        else:
            rows.append((number, first + [(f'"{parts[0]}', "string")]))
            for part in parts[1:-1]:
                rows.append((None, [(INDENT, "text"), (part, "string")]))
            rows.append((None, [(INDENT, "text"), (f'{parts[-1]}"', "string"), (comma, "brace")]))
        number += 1
    rows.append((number, [("}", "brace")]))
    return rows


def icons(ty):
    """Decorative toolbar icons (plain strokes, no external assets)."""
    def arrow(x, direction):
        tip, tail = (x, x + 12) if direction == "left" else (x + 12, x)
        sign = 1 if direction == "left" else -1
        return (
            f'<path d="M{tail} {ty} H{tip} M{tip + 6 * sign} {ty - 6} L{tip} {ty} L{tip + 6 * sign} {ty + 6}"/>'
        )

    return "".join(
        [
            arrow(26, "left"),
            f'<rect x="72" y="{ty - 8}" width="14" height="16" rx="2.5"/>',
            f'<path d="M75.5 {ty - 3} H82.5 M75.5 {ty + 2} H82.5"/>',
            arrow(124, "left"),
            arrow(160, "right"),
            f'<path d="M198 {ty - 7} V{ty + 7}"/>',
            f'<rect x="{WIDTH - 86}" y="{ty - 6}" width="12" height="12" rx="2.5"/>',
            f'<circle cx="{WIDTH - 52}" cy="{ty}" r="1.4"/>',
            f'<circle cx="{WIDTH - 44}" cy="{ty}" r="1.4"/>',
            f'<circle cx="{WIDTH - 36}" cy="{ty}" r="1.4"/>',
        ]
    )


def render_svg(profile):
    profile = dict(profile)
    profile["name"] = CARD["display_name"] or profile["name"]
    profile["title"] = CARD["title"] or profile["title"]
    profile["github"] = CARD["github_url"] or profile["github"]
    profile["website"] = CARD["website"] or profile["website"]
    profile["contact"] = CARD["contact"] or profile.get("contact", "")

    rows = build_rows(profile)
    height = CODE_TOP + PAD_TOP + len(rows) * LINE_H + PAD_BOTTOM
    c = COLORS

    rules = [
        ("text", "font-family:'JetBrains Mono','DejaVu Sans Mono',Menlo,Consolas,monospace;font-size:20px"),
        (".sans", "font-family:-apple-system,'Segoe UI',Helvetica,Arial,sans-serif;font-weight:600"),
        (".ic", f"stroke:{c['icon']};stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round;fill:none"),
        (".dot", f"fill:{c['icon']}"),
        (".gn", f"fill:{c['gutter']}"),
        (".text", f"fill:{c['text']}"),
        (".brace", f"fill:{c['brace']}"),
        (".key", f"fill:{c['key']}"),
        (".string", f"fill:{c['string']}"),
        (".number", f"fill:{c['number']}"),
    ]
    if CARD["animate"]:
        rules.append((
            "@keyframes row-in",
            "from{opacity:0;transform:translateX(-6px)}to{opacity:1;transform:translateX(0)}",
        ))
        rules.append((
            "@keyframes blink",
            "0%,49%{opacity:1}50%,100%{opacity:0}",
        ))
        rules.extend([
            (".code-row", "animation:row-in .45s ease-out both"),
            (".cursor", "animation:blink 1s steps(1) infinite"),
            (
                "@media (prefers-reduced-motion: reduce)",
                ".code-row,.cursor{animation:none;opacity:1;transform:none}",
            ),
        ])
    css = "".join(f"{selector}{{{declaration}}}" for selector, declaration in rules)

    title_y = TITLE_H / 2
    tool_y = TITLE_H + TOOL_H / 2
    head_y = TITLE_H + TOOL_H + 31

    out = [
        f'<svg width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="t">',
        f'<title id="t">{xml_escape(profile["name"])} - GitHub card</title>',
        f'<defs><clipPath id="c"><rect width="{WIDTH}" height="{height}" rx="18"/></clipPath>'
        f"<style>{css}</style></defs>",
        '<g clip-path="url(#c)">',
        f'<rect width="{WIDTH}" height="{height}" fill="{c["bg"]}"/>',
        f'<rect width="{WIDTH}" height="{TITLE_H}" fill="{c["titlebar"]}"/>',
        f'<circle cx="28" cy="{title_y}" r="8.5" fill="#ff5f57"/>',
        f'<circle cx="54" cy="{title_y}" r="8.5" fill="#febc2e"/>',
        f'<circle cx="80" cy="{title_y}" r="8.5" fill="#28c840"/>',
        f'<text class="sans" x="{WIDTH / 2}" y="{title_y + 7}" text-anchor="middle" '
        f'style="font-size:20px;fill:{c["title"]}">{xml_escape(CARD["file_name"])}</text>',
        f'<g class="ic"><path d="M{WIDTH - 50} {title_y - 6} H{WIDTH - 34} M{WIDTH - 50} {title_y} H{WIDTH - 34} '
        f'M{WIDTH - 50} {title_y + 6} H{WIDTH - 34}"/></g>',
        f'<path d="M0 {TITLE_H + TOOL_H} H{WIDTH}" stroke="{c["border"]}" fill="none"/>',
        f'<g class="ic">{icons(tool_y)}</g>',
        f'<text class="sans" x="{CODE_X - 16}" y="{head_y}" style="font-size:20px;fill:{c["title"]}">'
        f'{xml_escape(CARD["file_name"])}</text>',
    ]

    for index, (number, tokens) in enumerate(rows):
        baseline = CODE_TOP + PAD_TOP + index * LINE_H + BASELINE
        delay = f' style="animation-delay:{index * 0.08:.2f}s"' if CARD["animate"] else ""
        out.append(f'<g class="code-row"{delay}>')
        if number is not None:
            out.append(f'<text class="gn" x="{GUTTER_X}" y="{baseline}" text-anchor="end">{number}</text>')
        spans = "".join(
            f'<tspan class="{css_class}">{xml_escape(text)}</tspan>' for text, css_class in tokens if text
        )
        columns = sum(len(text) for text, _ in tokens)
        out.append(
            f'<text x="{CODE_X}" y="{baseline}" xml:space="preserve" '
            f'textLength="{columns * CHAR_W:.1f}" lengthAdjust="spacing">{spans}</text>'
        )
        if CARD["animate"] and index == len(rows) - 1:
            cursor_x = CODE_X + columns * CHAR_W
            out.append(
                f'<rect class="cursor" x="{cursor_x:.1f}" y="{baseline - 18}" '
                f'width="2" height="22" fill="{c["key"]}"/>'
            )
        out.append("</g>")

    out += [
        "</g>",
        f'<rect x="0.75" y="0.75" width="{WIDTH - 1.5}" height="{height - 1.5}" rx="17.5" '
        f'fill="none" stroke="{c["border"]}" stroke-width="1.5"/>',
        "</svg>",
    ]
    return "\n".join(out) + "\n"


def write_atomic(path, content):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    temp_path = f"{path}.tmp"
    with open(temp_path, "w", encoding="utf-8") as output:
        output.write(content)
    os.replace(temp_path, path)


def main():
    print(f"Fetching GitHub profile for user: {LOGIN} (simple card)...")
    try:
        profile = fetch_profile(LOGIN, TOKEN)
    except UserNotFound as error:
        print(f"error: {error}", file=sys.stderr)
        sys.exit(1)
    except FetchError as error:
        if os.path.exists(OUT_PATH):
            print(f"warning: {error}; keeping existing card at {OUT_PATH}", file=sys.stderr)
            return
        print(f"warning: {error}; writing placeholder card", file=sys.stderr)
        profile = placeholder_profile(LOGIN)
    write_atomic(OUT_PATH, render_svg(profile))
    print(f"Successfully generated simple card at: {OUT_PATH}")


if __name__ == "__main__":
    main()
