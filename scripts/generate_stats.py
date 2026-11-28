import argparse
import json
import math
import os
import re
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape


COLORS = [
    "#a855f7",  # Vivid Purple
    "#06b6d4",  # Cyan Pulse
    "#f43f5e",  # Rose Neon
    "#3b82f6",  # Electric Blue
    "#10b981",  # Emerald Mint
    "#f59e0b",  # Warm Amber
    "#ec4899",  # Hot Pink
    "#6366f1",  # Indigo Glow
]
NO_LANGUAGE_COLOR = "#94a3b8"


def normalize_login(login):
    login = login.strip().removeprefix("@")
    if not re.fullmatch(r"[A-Za-z0-9-]+", login):
        raise ValueError(
            "GitHub username must contain only letters, numbers, or hyphens."
        )
    return login


def fetch_account_languages(login, token=None):
    login = normalize_login(login)
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "rainbow-rose-visualization",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    page_size = 100
    page = 1
    language_counts = {}
    total_repositories = 0
    while True:
        url = (
            f"https://api.github.com/users/{quote(login, safe='')}/repos"
            f"?type=owner&visibility=public&per_page={page_size}&page={page}"
        )
        request = Request(url, headers=headers)
        try:
            with urlopen(request, timeout=20) as response:
                repositories = json.load(response)
        except HTTPError as error:
            raise RuntimeError(
                f"GitHub API request failed with HTTP {error.code}: {error.reason}"
            ) from error
        except URLError as error:
            raise RuntimeError(
                f"Could not connect to GitHub: {error.reason}"
            ) from error

        if not isinstance(repositories, list) or not all(
            isinstance(repository, dict) for repository in repositories
        ):
            raise RuntimeError("GitHub API returned an unexpected repositories response.")

        total_repositories += len(repositories)
        for repository in repositories:
            language = repository.get("language")
            if language is not None:
                if not isinstance(language, str):
                    raise RuntimeError(
                        "GitHub API returned an unexpected repository language."
                    )
                language_counts[language] = language_counts.get(language, 0) + 1

        if len(repositories) < page_size:
            break
        page += 1

    return language_counts, total_repositories


def chart_languages(languages, no_language_count=0, limit=7):
    entries = sorted(
        (
            (language, repository_count)
            for language, repository_count in languages.items()
            if repository_count
        ),
        key=lambda item: item[1],
        reverse=True,
    )
    if not entries and not no_language_count:
        raise ValueError("GitHub returned no language data for this account.")
    if len(entries) > limit:
        entries = entries[:limit] + [
            ("Other", sum(count for _, count in entries[limit:]))
        ]
    if no_language_count:
        entries.append(("No language", no_language_count))
    return entries


def color_for_language(language, index):
    if language == "No language":
        return NO_LANGUAGE_COLOR
    return COLORS[index % len(COLORS)]


def render_svg(login, languages, total_repositories):
    classified_repositories = sum(languages.values())
    if classified_repositories > total_repositories:
        raise ValueError("Language counts exceed the total number of repositories.")
    no_language_count = total_repositories - classified_repositories
    entries = chart_languages(languages, no_language_count=no_language_count)
    total = sum(repository_count for _, repository_count in entries)
    center_x, center_y = 225, 270
    max_radius = 160
    smallest_radius = max_radius * math.sqrt(
        min(repository_count for _, repository_count in entries)
        / max(repository_count for _, repository_count in entries)
    )
    inner_radius = min(28, smallest_radius * 0.4)

    login_label = escape(login, {'"': "&quot;"})
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="520" '
        'viewBox="0 0 800 520" role="img" style="background:transparent" '
        f'aria-label="Tech stack for GitHub user {login_label}">',
        "<title>Tech stack - @" + login_label + "</title>",
        "<desc>Primary programming languages across public repositories owned by "
        f"@{login_label}, grouped by repository count.</desc>",
        """<style>
          .eyebrow { fill: #7c3aed; }
          .title, .language, .center-count { fill: #24292f; }
          .subtitle, .legend-title, .repo-count, .center-label { fill: #57606a; }
          .orbit { fill: none; stroke: #8b5cf6; stroke-opacity: .22; }
          .divider { stroke: #8b5cf6; stroke-opacity: .22; }
          .slice {
            stroke: #ffffff;
            stroke-width: 3;
            stroke-linejoin: round;
            opacity: 0;
            animation: fade-in .65s ease-out both;
          }
          .center-ring { fill: none; stroke: #8b5cf6; stroke-opacity: .65; }
          .bar-track { fill: #8b5cf6; opacity: .12; }
          .eyebrow, .title, .subtitle, .orbit, .divider, .center-ring,
          .center-count, .center-label, .legend-title {
            opacity: 0;
            animation: fade-up .55s ease-out both;
          }
          .legend-row {
            opacity: 0;
            animation: slide-in .5s ease-out both;
          }
          .bar-fill {
            transform: scaleX(0);
            transform-box: fill-box;
            transform-origin: left center;
            animation: grow-bar .8s cubic-bezier(.2, .8, .2, 1) both;
          }
          @keyframes fade-in { to { opacity: 1; } }
          @keyframes fade-up {
            from { opacity: 0; transform: translateY(8px); }
            to { opacity: 1; transform: translateY(0); }
          }
          @keyframes slide-in {
            from { opacity: 0; transform: translateX(12px); }
            to { opacity: 1; transform: translateX(0); }
          }
          @keyframes grow-bar { to { transform: scaleX(1); } }
          @media (prefers-color-scheme: dark) {
            .title, .language, .center-count { fill: #f0f6fc; }
            .subtitle, .legend-title, .repo-count, .center-label { fill: #aab4c0; }
            .slice { stroke: #0d1117; }
          }
          @media (prefers-reduced-motion: reduce) {
            .slice, .eyebrow, .title, .subtitle, .orbit, .divider,
            .center-ring, .center-count, .center-label, .legend-title,
            .legend-row, .bar-fill {
              animation: none !important;
              opacity: 1 !important;
              transform: none !important;
            }
          }
        </style>""",
        f'<circle class="orbit" cx="{center_x}" cy="{center_y}" '
        f'r="{max_radius + 12}" stroke-width="1" style="animation-delay:.1s"/>',
        f'<circle class="orbit" cx="{center_x}" cy="{center_y}" '
        f'r="{max_radius + 20}" stroke-width="1" stroke-dasharray="2 7" '
        'style="animation-delay:.18s"/>',
        '<text class="eyebrow" x="225" y="44" text-anchor="middle" '
        'font-family="Arial, sans-serif" font-size="11" font-weight="700" '
        'letter-spacing="2" style="animation-delay:.08s">GITHUB PROFILE</text>',
        '<text class="title" x="225" y="76" text-anchor="middle" '
        'font-family="Arial, sans-serif" font-size="26" font-weight="700" '
        'style="animation-delay:.16s">'
        "Tech stack</text>",
        '<text class="subtitle" x="225" y="100" text-anchor="middle" '
        'font-family="Arial, sans-serif" font-size="13" '
        'style="animation-delay:.24s">'
        f"@{login_label} · {total} public repos</text>",
        '<line class="divider" x1="430" y1="126" x2="430" y2="455" '
        'style="animation-delay:.28s"/>',
        '<text class="legend-title" x="465" y="144" '
        'font-family="Arial, sans-serif" font-size="11" font-weight="700" '
        'letter-spacing="1.5" style="animation-delay:.32s">'
        "PRIMARY LANGUAGES</text>",
    ]

    largest = max(repository_count for _, repository_count in entries)
    sector_angle = 2 * math.pi / len(entries)
    for index, (language, repository_count) in enumerate(entries):
        start = -math.pi / 2 + index * sector_angle
        end = start + sector_angle
        radius = max_radius * math.sqrt(repository_count / largest)
        color = color_for_language(language, index)

        if len(entries) == 1:
            parts.append(
                f'<circle cx="{center_x}" cy="{center_y}" r="{radius:.2f}" '
                f'fill="{color}" class="slice" '
                f'style="animation-delay:{0.28 + index * 0.08:.2f}s"/>'
            )
        else:
            outer_start = (
                center_x + radius * math.cos(start),
                center_y + radius * math.sin(start),
            )
            outer_end = (
                center_x + radius * math.cos(end),
                center_y + radius * math.sin(end),
            )
            inner_start = (
                center_x + inner_radius * math.cos(start),
                center_y + inner_radius * math.sin(start),
            )
            inner_end = (
                center_x + inner_radius * math.cos(end),
                center_y + inner_radius * math.sin(end),
            )
            path = (
                f"M {inner_start[0]:.2f} {inner_start[1]:.2f} "
                f"L {outer_start[0]:.2f} {outer_start[1]:.2f} "
                f"A {radius:.2f} {radius:.2f} 0 0 1 "
                f"{outer_end[0]:.2f} {outer_end[1]:.2f} "
                f"L {inner_end[0]:.2f} {inner_end[1]:.2f} "
                f"A {inner_radius:.2f} {inner_radius:.2f} 0 0 0 "
                f"{inner_start[0]:.2f} {inner_start[1]:.2f} Z"
            )
            parts.append(
                f'<path d="{path}" fill="{color}" class="slice" '
                f'style="animation-delay:{0.28 + index * 0.08:.2f}s"/>'
            )

    if inner_radius >= 18:
        parts.extend(
            [
                f'<circle class="center-ring" cx="{center_x}" cy="{center_y}" '
                f'r="{inner_radius - 3:.2f}" stroke-width="1.5" '
                'style="animation-delay:.8s"/>',
                f'<text class="center-count" x="{center_x}" y="{center_y - 1}" '
                'text-anchor="middle" font-family="Arial, sans-serif" '
                'font-size="17" font-weight="700" style="animation-delay:.82s">'
                f"{total}</text>",
                f'<text class="center-label" x="{center_x}" y="{center_y + 12}" '
                'text-anchor="middle" font-family="Arial, sans-serif" '
                'font-size="7" font-weight="700" letter-spacing="1" '
                'style="animation-delay:.86s">REPOS</text>',
            ]
        )

    for index, (language, repository_count) in enumerate(entries):
        y = 181 + index * 38
        percentage = repository_count / total * 100
        label = escape(language)
        color = color_for_language(language, index)
        row_delay = 0.42 + index * 0.08
        bar_delay = row_delay + 0.18
        parts.extend(
            [
                f'<g class="legend-row" style="animation-delay:{row_delay:.2f}s">',
                f'<rect x="465" y="{y - 12}" width="11" height="11" rx="3" '
                f'fill="{color}"/>',
                f'<text class="language" x="485" y="{y - 2}" '
                'font-family="Arial, sans-serif" font-size="14" font-weight="600">'
                f"{label}</text>",
                f'<text class="repo-count" x="675" y="{y - 2}" '
                'text-anchor="end" font-family="Arial, sans-serif" font-size="11">'
                f"{repository_count} repo{'s' if repository_count != 1 else ''}</text>",
                f'<text class="language" x="785" y="{y - 2}" '
                'text-anchor="end" font-family="Arial, sans-serif" '
                f'font-size="12" font-weight="700">{percentage:.1f}%</text>',
                f'<rect class="bar-track" x="485" y="{y + 6}" '
                'width="300" height="4" rx="2"/>',
                f'<rect class="bar-fill" x="485" y="{y + 6}" '
                f'width="{300 * percentage / 100:.2f}" height="4" rx="2" '
                f'fill="{color}" style="animation-delay:{bar_delay:.2f}s"/>',
                "</g>",
            ]
        )

    parts.append("</svg>")
    return "\n".join(parts)


def main():
    parser = argparse.ArgumentParser(
        description="Generate a README-ready SVG from all of a GitHub user's public repositories."
    )
    parser.add_argument(
        "--username",
        default=os.environ.get("GITHUB_LOGIN"),
        help="GitHub username; defaults to GITHUB_LOGIN.",
    )
    parser.add_argument(
        "--output",
        default="assets/tech-stack.svg",
        help="Path for the generated SVG.",
    )
    args = parser.parse_args()
    if not args.username:
        parser.error("Provide --username or set GITHUB_LOGIN.")

    login = normalize_login(args.username)
    languages, total_repositories = fetch_account_languages(
        login, os.environ.get("GITHUB_TOKEN")
    )
    svg = render_svg(login, languages, total_repositories)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(svg, encoding="utf-8")
    print(f"Generated {output} for @{login}")


if __name__ == "__main__":
    main()
