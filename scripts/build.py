#!/usr/bin/env python3
"""Rebuild the generated parts of index.html from the files in content/.

    python scripts/build.py            # rebuild
    python scripts/build.py --force    # rebuild even over hand edits to generated parts

Each generated part of index.html sits between a pair of markers, e.g.

    <!-- build:news ... -->
    ...generated lines...
    <!-- /build:news -->

Only the lines between the markers are rewritten; the rest of the page is
edited by hand as before. The end marker carries a short fingerprint of what
was generated, so a hand edit between the markers stops the build instead of
being lost. Needs Python 3.11 or newer and no other packages.
"""
import hashlib
import html
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
PAGE = ROOT / "index.html"


class ContentError(Exception):
    """A problem in one of the content files, worded for the person editing it."""


# ---------------------------------------------------------------- helpers

def esc(text):
    return html.escape(text, quote=False)


def attr(text):
    return html.escape(text, quote=True)


LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


def rich(text):
    """Plain text in which [label](https://...) becomes a link."""
    out, pos = [], 0
    for m in LINK.finditer(text):
        out.append(esc(text[pos:m.start()]))
        out.append(f'<a href="{attr(m.group(2))}">{esc(m.group(1))}</a>')
        pos = m.end()
    out.append(esc(text[pos:]))
    return "".join(out)


def dashes(text):
    """Ranges such as 2016-2020 or 857-867 get an en dash."""
    return text.replace("-", "\u2013")


def load(name):
    path = CONTENT / name
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except FileNotFoundError:
        raise ContentError(f"{path.relative_to(ROOT).as_posix()} is missing")
    except tomllib.TOMLDecodeError as e:
        raise ContentError(f"{path.relative_to(ROOT).as_posix()}: {e}. "
                           "(Text must be in double quotes, and each line is  key = \"value\".)")


def check_entry(entry, where, allowed, required, text_only=True):
    unknown = sorted(set(entry) - set(allowed))
    if unknown:
        raise ContentError(f"{where}: unknown field(s) {', '.join(unknown)}. "
                           f"Allowed: {', '.join(allowed)}")
    for key in required:
        if key not in entry or entry[key] in ("", []):
            raise ContentError(f"{where}: '{key}' is missing")
    if not text_only:
        return
    for key, value in entry.items():
        if key == "authors":
            if not isinstance(value, list) or not all(isinstance(a, str) for a in value):
                raise ContentError(f'{where}: authors must look like ["First Last", "First Last"]')
        elif key == "acceptance":
            if not isinstance(value, (str, int, float)):
                raise ContentError(f'{where}: acceptance should look like "14%"')
        elif not isinstance(value, str):
            raise ContentError(f'{where}: {key} must be text in double quotes')


# ---------------------------------------------------------------- papers

# (column css suffix, heading, label for screen readers, {paper type: number prefix})
COLUMNS = [
    ("conf", "Conferences &amp; Journals", "Conference and journal papers",
     {"conference": "C", "journal": "J"}),
    ("workshop", "Workshops", "Workshop papers", {"workshop": "W"}),
    ("preprint", "Preprints", "Preprints", {"preprint": "P"}),
]
PREFIX = {t: p for _, _, _, types in COLUMNS for t, p in types.items()}
LINKS = [("paper", "paper"), ("arxiv", "arXiv"), ("code", "code"), ("slides", "slides"), ("video", "video")]
PAPER_FIELDS = ["type", "title", "authors", "venue", "venue_full", "note", "pages",
                "acceptance", "award"] + [key for key, _ in LINKS]


def initials(name):
    """Yogesh Simmhan -> Y.&nbsp;Simmhan; names already shortened stay as written."""
    parts = name.split()
    if len(parts) < 2:
        return esc(name)
    short = [p if p.endswith(".") else p[0] + "." for p in parts[:-1]]
    return "&nbsp;".join(esc(p) for p in short + [parts[-1]])


def authors_html(authors, me):
    shorten = len(authors) > 4
    out = []
    for name in authors:
        if name == me:
            out.append("<strong>" + "&nbsp;".join(esc(p) for p in name.split()) + "</strong>")
        elif shorten and name != "et al.":
            out.append(initials(name))
        else:
            out.append(esc(name))
    return ", ".join(out)


def paper_lines(p, number, me):
    arxiv = p.get("arxiv")
    href = arxiv if arxiv and arxiv != "soon" else p.get("paper")
    if href == "soon":
        href = None
    title = esc(p["title"])
    title = (f'<a href="{attr(href)}" class="papertitle">{title}</a>' if href
             else f'<span class="papertitle">{title}</span>')

    venue = f"<strong>{esc(p['venue'])}</strong>"
    if "venue_full" in p:
        venue += f" &middot; <em>{esc(p['venue_full'])}</em>"
    if "note" in p:
        venue += f" &middot; {esc(p['note'])}"
    if "pages" in p:
        venue += f", pages {esc(dashes(p['pages']))}"

    body = [
        f'<div class="pub-head"><span class="pub-id">[{number}]</span> {title}</div>',
        f'<div class="pub-authors">{authors_html(p["authors"], me)}</div>',
        f'<div class="pub-venue">{venue}</div>',
    ]
    if "acceptance" in p:
        rate = str(p["acceptance"]).strip()
        rate = rate if rate.endswith("%") else rate + "%"
        body.append(f'<div class="pub-rate"><strong>{esc(rate)}</strong> acceptance rate</div>')
    if "award" in p:
        body.append(f'<div class="pub-award"><span class="star">&#9733;</span> {esc(p["award"])}</div>')
    links = []
    for key, label in LINKS:
        if key in p:
            links.append(f"[{label} coming soon]" if p[key] == "soon"
                         else f'[<a href="{attr(p[key])}">{label}</a>]')
    if links:
        body.append(f'<div class="pub-links">{" ".join(links)}</div>')

    card = "pub pub-awarded" if "award" in p else "pub"
    return [f'<div class="{card}">'] + ["  " + line for line in body] + ["</div>"]


def render_papers():
    data = load("papers.toml")
    me = data.get("me")
    if not isinstance(me, str) or not me:
        raise ContentError('content/papers.toml: put  me = "Your Name"  at the top')
    papers = data.get("paper", [])
    for i, p in enumerate(papers):
        where = f'content/papers.toml, paper {i + 1} ("{p.get("title", "no title")}")'
        check_entry(p, where, PAPER_FIELDS, ["type", "title", "authors", "venue"])
        if p["type"] not in PREFIX:
            raise ContentError(f"{where}: type must be one of {', '.join(PREFIX)}")
        if me not in p["authors"]:
            raise ContentError(f'{where}: "{me}" is not among the authors (check the spelling)')

    # Number each kind from the bottom up, so the newest paper has the highest number.
    numbers, seen = {}, {}
    for i in reversed(range(len(papers))):
        prefix = PREFIX[papers[i]["type"]]
        seen[prefix] = seen.get(prefix, 0) + 1
        numbers[i] = f"{prefix}{seen[prefix]}"

    lines = ['<div class="pub-columns">', ""]
    for css, heading, label, types in COLUMNS:
        column = [i for i, p in enumerate(papers) if p["type"] in types]
        lines += [
            f'  <section class="pub-col pub-col-{css}">',
            f'    <h3 class="pub-col-title">{heading} <span class="pub-count">{len(column)}</span></h3>',
            f'    <div class="pub-scroll" tabindex="0" role="region" aria-label="{label}">',
            "",
        ]
        for i in column:
            lines += ["      " + line for line in paper_lines(papers[i], numbers[i], me)] + [""]
        lines += ["    </div>", "  </section>", ""]
    lines.append("</div>")
    return lines, f"{len(papers)} papers"


# ---------------------------------------------------------------- news and lists

NEWS_CLASS = {"conference": "news-conf", "journal": "news-conf", "workshop": "news-workshop",
              "preprint": "news-preprint", "award": "news-award", "other": "news-other"}


def render_news():
    items = load("news.toml").get("news", [])
    lines = []
    for i, n in enumerate(items):
        where = f"content/news.toml, item {i + 1}"
        check_entry(n, where, ["date", "type", "text"], ["date", "text"])
        kind = n.get("type", "other")
        if kind not in NEWS_CLASS:
            raise ContentError(f"{where}: type must be one of {', '.join(NEWS_CLASS)}")
        lines.append(f'<div class="news-item {NEWS_CLASS[kind]}"><span class="news-date">{esc(n["date"])}</span> '
                     f'<em>{rich(n["text"])}</em></div>')
    return lines, f"{len(items)} news items"


CV_LISTS = {"education": "education", "awards": "award", "service": "service", "teaching": "teaching"}


def make_list_renderer(region, key):
    def render():
        items = load("cv.toml").get(key, [])
        lines = []
        for i, item in enumerate(items):
            check_entry(item, f"content/cv.toml, [[{key}]] entry {i + 1}", ["date", "text"], ["text"])
            date = f'<span class="cv-date">{esc(dashes(item["date"]))}</span>' if item.get("date") else ""
            lines.append(f"<li>{date}{rich(item['text'])}</li>")
        return lines, f"{region} {len(items)}"
    return render


# ---------------------------------------------------------------- citations

def line_chart(years):
    """Citations per year as a small line chart (inline SVG; colours come from the
    stylesheet, so it follows light and dark mode). Each point has a hover tooltip;
    only the latest value is printed."""
    width, height = 340, 84
    left, right, top, bottom = 22, 36, 12, 22      # room for the end value and the years
    plot_w, plot_h = width - left - right, height - top - bottom
    base = top + plot_h                            # y of zero citations
    tallest = max(count for _, count in years) or 1
    step = plot_w / (len(years) - 1) if len(years) > 1 else 0
    points = [(left + (i * step if len(years) > 1 else plot_w / 2), base - plot_h * count / tallest)
              for i, (_, count) in enumerate(years)]

    def xy(x, y):
        return f"{x:.1f},{y:.1f}"

    line = "M" + " L".join(xy(x, y) for x, y in points)
    area = f"{line} L{xy(points[-1][0], base)} L{xy(points[0][0], base)} Z"
    summary = ", ".join(f"{year}: {count}" for year, count in years)
    out = [f'<svg class="cite-chart" viewBox="0 0 {width} {height}" role="img" '
           f'aria-label="Citations per year. {summary}">',
           f'  <line class="cite-axis" x1="{left - 12}" y1="{base}" x2="{width - right + 12}" y2="{base}"/>',
           f'  <path class="cite-area" d="{area}"/>',
           f'  <path class="cite-line" d="{line}"/>']
    for (year, count), (x, y) in zip(years, points):
        out += [f'  <g class="cite-point"><title>{year}: {count} citation{"" if count == 1 else "s"}</title>',
                f'    <circle class="cite-hit" cx="{x:.1f}" cy="{y:.1f}" r="12"/>'
                f'<circle class="cite-dot" cx="{x:.1f}" cy="{y:.1f}" r="5"/></g>',
                f'  <text class="cite-year" x="{x:.1f}" y="{height - 4}" text-anchor="middle">{year}</text>']
    (x, y), count = points[-1], years[-1][1]
    out.append(f'  <text class="cite-value" x="{x + 10:.1f}" y="{y + 5:.1f}">{count}</text>')
    out.append("</svg>")
    return out


def render_citations():
    data = load("citations.toml")
    where = "content/citations.toml"
    fields = ["updated", "since", "all", "recent"]
    check_entry(data, where, fields + ["per_year"], fields, text_only=False)
    for table in ("all", "recent") + (("per_year",) if "per_year" in data else ()):
        if not isinstance(data[table], dict):
            raise ContentError(f"{where}: [{table}] should be a section of  name = number  lines")

    def number(table, key):
        value = data[table].get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ContentError(f"{where}: [{table}] needs  {key} = <a whole number>")
        return value

    rows = [("Citations", "citations"), ("h-index", "h_index"), ("i10-index", "i10_index")]
    lines = ['<table class="scholar-table">',
             f'  <tr><td></td><td><strong>All</strong></td><td><strong>Since {esc(str(data["since"]))}</strong></td></tr>']
    for label, key in rows:
        lines.append(f"  <tr><td>{label}</td><td>{number('all', key)}</td><td>{number('recent', key)}</td></tr>")
    lines.append("</table>")
    if "per_year" in data:
        try:
            years = sorted((int(year), count) for year, count in data["per_year"].items())[-5:]
        except ValueError:
            years = None
        if not years or not all(isinstance(c, int) and not isinstance(c, bool) and c >= 0 for _, c in years):
            raise ContentError(f"{where}: [per_year] lines look like  2026 = 35")
        lines += line_chart(years)
    lines.append(f'<div class="pub-note" style="text-align:right;">Last updated {esc(str(data["updated"]))}</div>')
    return lines, f"citations {number('all', 'citations')}"


REGIONS = {"papers": render_papers, "news": render_news, "citations": render_citations}
REGIONS.update({region: make_list_renderer(region, key) for region, key in CV_LISTS.items()})


# ---------------------------------------------------------------- page

SOURCE = {"papers": "content/papers.toml", "news": "content/news.toml", "citations": "content/citations.toml"}
SOURCE.update({region: "content/cv.toml" for region in CV_LISTS})

START = re.compile(r"^([ \t]*)<!-- build:(\w+)\b.*-->\s*$")
END = re.compile(r"^([ \t]*)<!-- /build:(\w+)(?: (\w+))? -->\s*$")


def fingerprint(lines):
    """Short hash of a generated part, stored in its end marker, so that a hand edit
    made inside index.html is noticed instead of being silently overwritten."""
    text = "\n".join(line.strip() for line in lines if line.strip())
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]


def build(page, force=False):
    nl = "\r\n" if "\r\n" in page else "\n"
    lines = page.split(nl)
    out, done, summary, i = [], set(), [], 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        m = START.match(line)
        i += 1
        if not m:
            continue
        indent, name = m.groups()
        if name not in REGIONS:
            raise ContentError(f"index.html has a marker for an unknown part: build:{name}")
        first = i
        while i < len(lines) and not ((e := END.match(lines[i])) and e.group(2) == name):
            i += 1
        if i == len(lines):
            raise ContentError(f"index.html: the end marker <!-- /build:{name} --> is missing")
        end_indent, _, stored = e.groups()
        if stored and stored != fingerprint(lines[first:i]) and not force:
            raise ContentError(
                f"the '{name}' part of index.html was edited by hand since it was last built, "
                f"and building would overwrite that edit. Make the change in {SOURCE[name]} "
                "instead, then build again. (To throw the hand edit away, run "
                "python scripts/build.py --force)")
        generated, note = REGIONS[name]()
        generated = [indent + g if g else "" for g in generated]
        out += generated
        out.append(f"{end_indent}<!-- /build:{name} {fingerprint(generated)} -->")
        done.add(name)
        summary.append(note)
        i += 1
    missing = sorted(set(REGIONS) - done)
    if missing:
        raise ContentError(f"index.html is missing the markers for: {', '.join(missing)}")
    return nl.join(out), summary


def main():
    with open(PAGE, encoding="utf-8", newline="") as f:
        page = f.read()
    try:
        new, summary = build(page, force="--force" in sys.argv[1:])
    except ContentError as e:
        print(f"Nothing changed. Problem: {e}", file=sys.stderr)
        return 1
    if new == page:
        print("index.html is already up to date (" + ", ".join(summary) + ").")
    else:
        with open(PAGE, "w", encoding="utf-8", newline="") as f:
            f.write(new)
        print("Updated index.html (" + ", ".join(summary) + ").")
    return 0


if __name__ == "__main__":
    sys.exit(main())
