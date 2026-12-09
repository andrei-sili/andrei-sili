#!/usr/bin/env python3
"""Generate the SVG panels of the GitHub profile README.

The profile looks like one terminal screen split into panels. Every panel is built per
language (en, de) and per theme (dark, light); the README picks the theme with <picture>
and prefers-color-scheme. Live numbers (stats panel, contribution ring) come from
data/github-stats.json, which scripts/fetch_github_stats.py refreshes; brand icons come
from scripts/icons.json (simple-icons, CC0-1.0). Nothing is fetched here.

Usage: python3 scripts/build_profile_assets.py
Output: assets/<panel>-<lang>-<theme>.svg and assets/link-<name>-<lang>-<theme>.svg
"""

from __future__ import annotations

import hashlib
import functools
import json
import math
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ICONS = json.loads(Path(__file__).with_name("icons.json").read_text())["icons"]
STATS = json.loads((ROOT / "data" / "github-stats.json").read_text())

W = 840
MONO = "'JetBrains Mono', 'Cascadia Code', 'SFMono-Regular', Menlo, Consolas, 'Liberation Mono', monospace"

THEMES = {
    "dark": {
        "dark": True,
        "screen": "#0a0f14", "grid": "#0f1820", "bar": "#0e1822", "line": "#1b2a38", "frame": "#24405a",
        "text": "#d7e3ee", "dim": "#7f93a8", "faint": "#4b5d70", "empty": "#22303d",
        "sap": "#4db1ff", "backend": "#3cc4a8", "frontend": "#a48bff", "devops": "#f0a93b", "ai": "#ff6b9f",
        "ok": "#5dc122",
        # GitHub's contribution-graph greens: no activity, then four levels
        "activity": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
    },
    "light": {
        "dark": False,
        "screen": "#f6f8fa", "grid": "#edf0f3", "bar": "#ffffff", "line": "#d8dee4", "frame": "#d0d7de",
        "text": "#1f2328", "dim": "#59636e", "faint": "#8c959f", "empty": "#d0d7de",
        "sap": "#0969da", "backend": "#1a7f64", "frontend": "#8250df", "devops": "#9a6700", "ai": "#bf3989",
        "ok": "#1a7f37",
        "activity": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
    },
}
C: dict = dict(THEMES["dark"])  # the active theme; main() switches it

# ---------------------------------------------------------------- primitives


def tw(s: str, size: float) -> float:
    return len(s) * size * 0.6


def t(x, y, s, size: float = 12, fill=None, weight=400, anchor="start", extra=""):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill or C["text"]}" text-anchor="{anchor}"{extra}>{escape(s)}</text>')


def spans(x, y, parts, size: float = 12, anchor="start"):
    """One line made of (text, colour, weight) runs."""
    inner = "".join(f'<tspan fill="{c}" font-weight="{w}">{escape(s)}</tspan>' for s, c, w in parts)
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" xml:space="preserve">{inner}</text>'


def luminance(hex6: str) -> float:
    r, g, b = (int(hex6[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def glow() -> str:
    """Neon glow on the dark theme only; on paper it would just blur the text."""
    return ' filter="url(#glow)"' if C["dark"] else ""


def icon(slug, x, y, size):
    data = ICONS[slug]
    lum = luminance(data["hex"])
    if C["dark"]:
        color = "#" + data["hex"] if lum >= 0.22 else C["text"]
    else:
        color = "#" + data["hex"] if lum <= 0.72 else C["text"]
    return (f'<g transform="translate({x:.1f},{y:.1f}) scale({size / 24:.4f})">'
            f'<path d="{data["path"]}" fill="{color}"/></g>')


def defs(grid_x=0):
    """Shared defs; grid_x shifts the grid so slices placed side by side line up."""
    return ('<defs>'
            f'<pattern id="grid" x="{grid_x}" width="24" height="24" patternUnits="userSpaceOnUse">'
            f'<path d="M24 0H0V24" fill="none" stroke="{C["grid"]}" stroke-width="1"/></pattern>'
            '<filter id="glow" x="-20%" y="-40%" width="140%" height="180%">'
            '<feGaussianBlur stdDeviation="2.4" result="b"/>'
            '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
            '</defs>')


def screen(h, w=W):
    return (f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" fill="{C["screen"]}"/>'
            f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" fill="url(#grid)"/>'
            f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" fill="none" stroke="{C["frame"]}"/>')


def doc(h, body, title, w=W):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'font-family="{MONO}" role="img" aria-label="{escape(title)}"><title>{escape(title)}</title>'
            f'{defs()}{screen(h, w)}{body}</svg>\n')


def header(path, number, command, comment=""):
    """Section title (~/path), its number, an underline and the command line below it."""
    p = [spans(28, 40, [("~/", C["sap"], 700), (path, C["text"], 700)], size=17),
         t(W - 28, 40, f"// {number:02d}", 11.5, C["faint"], anchor="end"),
         f'<line x1="28" y1="52" x2="{W - 28}" y2="52" stroke="{C["line"]}"/>',
         f'<line x1="28" y1="52" x2="{28 + tw("~/" + path, 17) + 8:.1f}" y2="52" stroke="{C["sap"]}" stroke-width="2"/>']
    if command:
        run = [("$ ", C["backend"], 700), (command, C["text"], 400)]
        if comment:
            run.append(("  # " + comment, C["faint"], 400))
        p.append(spans(28, 80, run, size=12.5))
    return "".join(p)


def tile(x, y, w, h, label, value, sub, color):
    return (f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{h}" fill="{C["bar"]}" stroke="{C["line"]}"/>'
            + t(x + 14, y + 22, label, 10.5, C["dim"])
            + t(x + 14, y + 52, value, 26, color, 700, extra=glow())
            + t(x + 14, y + h - 12, sub, 10.5, C["faint"]))


# ---------------------------------------------------------------- dot-matrix name

GLYPHS = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    " ": ["....."] * 7,
}


def dot_matrix(text, x, y, cell):
    """Text drawn as a contribution graph: lit cells in mixed greens, the rest as quiet days."""
    rects = []
    cols = len(text) * 6 - 1
    for col in range(cols):
        i, c = divmod(col, 6)
        glyph = GLYPHS[text[i]]
        for r in range(7):
            lit = c < 5 and glyph[r][c] == "#"
            roll = int(hashlib.sha1(f"{col}:{r}".encode(), usedforsecurity=False).hexdigest()[:2], 16) % 10
            act = C["activity"]
            if C["dark"]:  # mixed greens and a few faint "quiet days" around the letters
                color = (act[2] if roll < 2 else act[3] if roll < 6 else act[4]) if lit else (act[1] if roll == 0 else act[0])
            else:  # on paper the letters need the darker greens and a clean background
                color = (act[2] if roll < 1 else act[3] if roll < 5 else act[4]) if lit else act[0]
            rects.append(f'<rect x="{x + col * cell:.1f}" y="{y + r * cell:.1f}" width="{cell - 1.5:.1f}" '
                         f'height="{cell - 1.5:.1f}" rx="1.5" fill="{color}"/>')
    return "<g>" + "".join(rects) + "</g>"


# ---------------------------------------------------------------- content

TEXT = {
    "en": {
        "status_right": "OPEN TO WORK · FROM 03/2027",
        "hero_lines": [
            [(">> ", "sap"), ("Backend Developer · API integration", "text")],
            [(">> ", "sap"), ("SAP Backend Developer – ABAP Cloud · RAP, CDS", "text")],
            [(">> ", "sap"), ("SAP Implementation Consultant – End-to-End Business Processes", "text")],
        ],
        "hero_codes": ["IHK ✓ 07/2026", "C_ABAPD · 02/2027", "C_IEE2E · 02/2027"],
        "hero_title": "Andrei Sili. Backend Developer for API integration, IHK 07/2026; SAP Backend "
                      "Developer – ABAP Cloud (RAP, CDS), certification C_ABAPD 02/2027; SAP Implementation Consultant for "
                      "End-to-End Business Processes, certification C_IEE2E 02/2027. Open to work from 03/2027.",
        "links": {"email": ("Email", "andrei.sili1985@gmail.com"), "linkedin": ("LinkedIn", "in/andrei-sili"),
                  "website": ("Website", "andreisili.com")},
        "stats": {
            "labels": ["contributions, 365 days", "active days", "current streak", "busiest day"],
            "subs": ["since {first}", "of the last 365", "longest: {longest}d", "{busiest_date}"],
            "kv": ["public repos", "member since", "top language", "based in"],
            "based": "Stolberg, DE",
            "langs": "top languages, public repos",
            "other": "Other",
            "sync": "last sync",
            "title": "GitHub stats: {total} contributions in the last 365 days, {active} active days, current "
                     "streak {streak} days, busiest day {busiest}; top language {top}.",
        },
        "stack_title": "Tech stack",
        "projects_title": "Projects",
        "ring": {"center": "contributions in 365 days", "active": "active days", "busiest": "busiest day",
                 "note": "one bar per day",
                 "title": "Contributions: the last 365 days as a ring, one bar per day; {total} contributions, "
                          "{active} active days, busiest day {date} with {count}.", "months": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()},
        "stack_desc": {"backend": "python + java", "sap": "in training, 02/2027", "frontend": "react + next.js",
                       "devops": "ship + test", "ai": "agentic coding"},
        "stack_extra": {"sap": ["RAP", "CDS", "OData V4", "SAP BTP", "S/4HANA", "ABAP Unit"],
                        "frontend": ["NiceGUI"],
                        "devops": ["Trivy, gitleaks"],
                        "ai": ["OpenAI Codex", "subagents", "skills + hooks", "git worktrees", "evals"]},
        "projects": {
            "ecommerce": ("ecommerce-microservices", "6 services",
                          ["Event-driven shop: 6 microservices behind", "Kong, RabbitMQ outbox, Kubernetes, CI gates"]),
            "jobdeck": ("jobdeck", "open source",
                        ["Job search cockpit: finds postings, drafts", "cover letters with Claude, sends on approval"]),
            "pm": ("project-manager-api", "live demo",
                   ["Team workspace: Kanban board, real-time", "updates over WebSockets, time tracking"]),
            "lms": ("lms-api", "REST API",
                    ["Learning management REST API: courses,", "lessons, quizzes and subscriptions"]),
        },
        "ai": {
            "human": "human", "human_in": ["sets the goal"], "human_out": ["approves at", "3 gates"],
            "lead": "lead agent", "lead_sub": ["plans, delegates,", "checks hand-offs"],
            "roles": "14 agent roles",
            "role_chips": ["analyst", "architect", "developer", "qa", "reviewer", "security", "devops", "sre"],
            "rules": "rules in code",
            "rule_lines": ["file ownership", "shell policy", "audit log", "tests re-run"],
            "tiles": [("sap-team", ["25 roles along the", "SAP Activate phases"]),
                      ("evals", ["fixtures, scorecards,", "benchmark runs"]),
                      ("llm-in-products", ["jobdeck: structured outputs,", "cost control, injection defense"])],
        },
        "ai_title": "AI-assisted engineering: a human sets the goal, a lead agent plans and delegates to 14 agent "
                    "roles, rules are enforced in code (file ownership, shell policy, audit log, tests re-run), and "
                    "the human approves at three gates. Also an SAP team with 25 roles along SAP Activate, evals, and "
                    "LLMs in products such as jobdeck.",
        "certs": [
            (True, "IHK", "", "IT Specialist for Application Development", "passed 07/2026"),
            (False, "SAP", "C_ABAPD", "Backend Developer – ABAP Cloud", "exam 02/2027"),
            (False, "SAP", "C_IEE2E", "Implementation Consultant – End-to-End Business Processes", "exam 02/2027"),
            (True, "BSI", "", "IT-Grundschutz-Praktiker", "passed 2024"),
        ],
        "langs_label": "languages spoken",
        "langs": [("ro", "Romanian", "native"), ("ru", "Russian", "fluent"), ("de", "German", "C1"),
                  ("gb", "English", "advanced")],
        "certs_title": "Certifications: IHK Fachinformatiker für Anwendungsentwicklung, passed 07/2026; SAP Certified "
                       "Backend Developer ABAP Cloud (C_ABAPD), exam 02/2027; SAP Certified "
                       "Implementation Consultant End-to-End Business Processes in SAP (C_IEE2E), exam 02/2027; BSI "
                       "IT-Grundschutz-Praktiker, 2024. Languages: Romanian native, Russian fluent, German C1, "
                       "English advanced.",
    },
    "de": {
        "status_right": "OFFEN FÜR NEUE STELLEN · AB 03/2027",
        "hero_lines": [
            [(">> ", "sap"), ("Backend-Entwickler · API-Integration", "text")],
            [(">> ", "sap"), ("SAP-Backend-Entwickler – ABAP Cloud · RAP, CDS", "text")],
            [(">> ", "sap"), ("SAP-Implementierungsberater – End-to-End-Geschäftsprozesse", "text")],
        ],
        "hero_codes": ["IHK ✓ 07/2026", "C_ABAPD · 02/2027", "C_IEE2E · 02/2027"],
        "hero_title": "Andrei Sili. Backend-Entwickler für API-Integration, IHK 07/2026; "
                      "SAP-Backend-Entwickler – ABAP Cloud (RAP, CDS), Zertifizierung C_ABAPD 02/2027; "
                      "SAP-Implementierungsberater für End-to-End-Geschäftsprozesse, Zertifizierung C_IEE2E "
                      "02/2027. Offen für neue Stellen ab 03/2027.",
        "links": {"email": ("E-Mail", "andrei.sili1985@gmail.com"), "linkedin": ("LinkedIn", "in/andrei-sili"),
                  "website": ("Website", "andreisili.com")},
        "stats": {
            "labels": ["Beiträge, 365 Tage", "aktive Tage", "aktuelle Serie", "aktivster Tag"],
            "subs": ["seit {first}", "von den letzten 365", "längste: {longest} Tage", "{busiest_date}"],
            "kv": ["öffentl. Repos", "Mitglied seit", "Top-Sprache", "Standort"],
            "based": "Stolberg (Rhld.)",
            "langs": "Top-Sprachen, öffentliche Repos",
            "other": "Andere",
            "sync": "zuletzt aktualisiert",
            "title": "GitHub-Statistik: {total} Beiträge in den letzten 365 Tagen, {active} aktive Tage, aktuelle "
                     "Serie {streak} Tage, aktivster Tag {busiest}; Top-Sprache {top}.",
        },
        "stack_title": "Technologien",
        "projects_title": "Projekte",
        "labels": {"MCP servers": "MCP-Server"},
        "ring": {"center": "Beiträge in 365 Tagen", "active": "aktive Tage", "busiest": "aktivster Tag",
                 "note": "ein Balken pro Tag",
                 "title": "Beiträge: die letzten 365 Tage als Ring, ein Balken pro Tag; {total} Beiträge, "
                          "{active} aktive Tage, aktivster Tag {date} mit {count}.", "months": "Jan Feb Mär Apr Mai Jun Jul Aug Sep Okt Nov Dez".split()},
        "stack_desc": {"backend": "Python + Java", "sap": "Weiterbildung, 02/2027", "frontend": "React + Next.js",
                       "devops": "ausliefern + testen", "ai": "Agentic Coding"},
        "stack_extra": {"sap": ["RAP", "CDS", "OData V4", "SAP BTP", "S/4HANA", "ABAP Unit"],
                        "frontend": ["NiceGUI"],
                        "devops": ["Trivy, gitleaks"],
                        "ai": ["OpenAI Codex", "Subagenten", "Skills + Hooks", "Git-Worktrees", "Evals"]},
        "projects": {
            "ecommerce": ("ecommerce-microservices", "6 Services",
                          ["Ereignisgetriebener Shop: 6 Microservices", "hinter Kong, RabbitMQ-Outbox, Kubernetes"]),
            "jobdeck": ("jobdeck", "Open Source",
                        ["Bewerbungscockpit: findet Stellen, schreibt", "Anschreiben mit Claude, sendet nach Freigabe"]),
            "pm": ("project-manager-api", "Live-Demo",
                   ["Team-Workspace: Kanban-Board, Echtzeit-", "Updates per WebSocket, Zeiterfassung"]),
            "lms": ("lms-api", "REST-API",
                    ["REST-API für ein Lernmanagementsystem:", "Kurse, Lektionen, Quizze, Abonnements"]),
        },
        "ai": {
            "human": "Mensch", "human_in": ["gibt das Ziel", "vor"], "human_out": ["Freigabe an", "drei Gates"],
            "lead": "Lead-Agent", "lead_sub": ["plant, delegiert,", "prüft Übergaben"],
            "roles": "14 Agentenrollen",
            "role_chips": ["Analyse", "Architektur", "Entwicklung", "QA", "Review", "Security", "DevOps", "SRE"],
            "rules": "Regeln im Code",
            "rule_lines": ["Dateizuständigkeit", "Shell-Richtlinie", "Audit-Log", "Tests nachgeprüft"],
            "tiles": [("sap-team", ["25 Rollen entlang der", "SAP-Activate-Phasen"]),
                      ("evals", ["Fixtures, Scorecards,", "Benchmark-Läufe"]),
                      ("llm-im-produkt", ["jobdeck: Structured Outputs,", "Kostenkontrolle, Injection-Schutz"])],
        },
        "ai_title": "KI-gestützte Softwareentwicklung: Ein Mensch gibt das Ziel vor, ein Lead-Agent plant und "
                    "delegiert an 14 Agentenrollen, Regeln werden im Code durchgesetzt (Dateizuständigkeit, "
                    "Shell-Richtlinie, Audit-Log, Tests werden nachgeprüft), und der Mensch erteilt an drei Gates die Freigabe. "
                    "Außerdem ein SAP-Team mit 25 Rollen entlang SAP Activate, Evals und LLMs im Produkt wie jobdeck.",
        "certs": [
            (True, "IHK", "", "Fachinformatiker für Anwendungsentwicklung", "bestanden 07/2026"),
            (False, "SAP", "C_ABAPD", "Backend Developer – ABAP Cloud", "Prüfung 02/2027"),
            (False, "SAP", "C_IEE2E", "Implementation Consultant – End-to-End Business Processes", "Prüfung 02/2027"),
            (True, "BSI", "", "IT-Grundschutz-Praktiker", "bestanden 2024"),
        ],
        "langs_label": "gesprochene Sprachen",
        "langs": [("ro", "Rumänisch", "Muttersprache"), ("ru", "Russisch", "fließend"), ("de", "Deutsch", "C1"),
                  ("gb", "Englisch", "fortgeschritten")],
        "certs_title": "Zertifikate: IHK Fachinformatiker für Anwendungsentwicklung, bestanden 07/2026; SAP Certified "
                       "Backend Developer ABAP Cloud (C_ABAPD), Prüfung 02/2027; SAP Certified "
                       "Implementation Consultant End-to-End Business Processes in SAP (C_IEE2E), Prüfung 02/2027; BSI "
                       "IT-Grundschutz-Praktiker, 2024. Sprachen: Rumänisch Muttersprache, Russisch fließend, Deutsch "
                       "C1, Englisch fortgeschritten.",
    },
}

MONTHS = {"en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()}


def fmt_date(iso: str, lang: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day:02d}.{d.month:02d}.{d.year}" if lang == "de" else f"{d.day} {MONTHS['en'][d.month - 1]} {d.year}"


def fmt_pct(v: float, lang: str) -> str:
    return f"{v:.1f}%" if lang == "en" else f"{v:.1f} %".replace(".", ",")


def fmt_num(n: int, lang: str) -> str:
    return f"{n:,}".replace(",", "." if lang == "de" else ",")


# ---------------------------------------------------------------- panels


def hero(tx):
    h = 186
    p = [f'<rect x="1" y="1" width="{W - 2}" height="30" fill="{C["bar"]}"/>',
         f'<line x1="1" y1="31" x2="{W - 1}" y2="31" stroke="{C["line"]}"/>',
         t(20, 20, "ADT://ANDREI-SILI", 10.5, C["sap"], 700),
         f'<circle cx="{W - 20 - tw(tx["status_right"], 10.5) - 12:.1f}" cy="16" r="4" fill="{C["ok"]}"/>',
         t(W - 20, 20, tx["status_right"], 10.5, C["ok"], 700, anchor="end"),
         dot_matrix("ANDREI SILI", 28, 52, 7.5)]
    for i, (line, code) in enumerate(zip(tx["hero_lines"], tx["hero_codes"])):
        y = 128 + i * 22
        p.append(spans(28, y, [(s, C[c], 700 if c == "sap" else 400) for s, c in line], 13))
        if code:
            color = C["ok"] if "✓" in code else C["dim"]
            p.append(t(W - 28, y, code, 11.5, color, 700 if "✓" in code else 400, anchor="end"))
    return doc(h, "".join(p), tx["hero_title"])


def link_button(kind, label, sub):
    w, h = 272, 60
    glyph = {
        "email": f'<rect x="20" y="21" width="20" height="15" rx="2" fill="none" stroke="{C["sap"]}" stroke-width="1.6"/>'
                 f'<path d="M21 23 L30 30 L39 23" fill="none" stroke="{C["sap"]}" stroke-width="1.6"/>',
        "linkedin": t(30, 34, "in", 13, C["sap"], 700, anchor="middle")
                    + f'<rect x="19" y="19" width="22" height="20" rx="3" fill="none" stroke="{C["sap"]}" stroke-width="1.6"/>',
        "website": f'<circle cx="30" cy="29" r="10" fill="none" stroke="{C["sap"]}" stroke-width="1.6"/>'
                   f'<ellipse cx="30" cy="29" rx="4.5" ry="10" fill="none" stroke="{C["sap"]}" stroke-width="1.4"/>'
                   f'<line x1="20" y1="29" x2="40" y2="29" stroke="{C["sap"]}" stroke-width="1.4"/>',
    }[kind]
    body = (f'<rect x="12" y="15" width="36" height="30" fill="{C["bar"]}" stroke="{C["line"]}"/>{glyph}'
            + t(60, 28, label, 13, C["sap"], 700) + t(60, 45, sub, 11, C["dim"]))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'font-family="{MONO}" role="img" aria-label="{escape(label + ": " + sub)}"><title>{escape(label)}</title>'
            f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" fill="{C["screen"]}" stroke="{C["frame"]}"/>'
            + body + "</svg>\n")


def stats_panel(tx, lang):
    s, st = tx["stats"], STATS
    h = 312
    p = [header("stats", 5, None)]
    tw_, gap, y = (W - 56 - 3 * 12) / 4, 12, 70
    streak = st["current_streak"]
    streak_txt = f"{streak}d" if lang == "en" else f"{streak} Tag" if streak == 1 else f"{streak} Tage"
    values = [fmt_num(st["contributions"], lang), str(st["active_days"]), streak_txt, str(st["busiest_day"]["count"])]
    subs = [sub.format(first=fmt_date(st["first_day"], lang), longest=st["longest_streak"],
                       busiest_date=fmt_date(st["busiest_day"]["date"], lang)) for sub in s["subs"]]
    colors = [C["sap"], C["backend"], C["devops"], C["ai"]]
    for i in range(4):
        p.append(tile(28 + i * (tw_ + gap), y, tw_, 82, s["labels"][i], values[i], subs[i], colors[i]))
    # key-value box
    y2, bw = 166, 300
    p.append(f'<rect x="28" y="{y2}" width="{bw}" height="114" fill="{C["bar"]}" stroke="{C["line"]}"/>')
    member = date.fromisoformat(st["member_since"])
    since = f"{member.month:02d}/{member.year}"
    top = st["languages"][0]["name"] if st["languages"] else "-"
    vals = [str(st["public_repos"]), since, top, s["based"]]
    for i, (k, v) in enumerate(zip(s["kv"], vals)):
        dots = "." * max(2, 17 - len(k))
        p.append(spans(44, y2 + 30 + i * 22, [(k, C["sap"], 400), (" " + dots + " ", C["faint"], 400),
                                               (v, C["text"], 700)], 12))
    # languages box
    lx, lw = 28 + bw + 12, W - 28 - (28 + bw + 12)
    p.append(f'<rect x="{lx}" y="{y2}" width="{lw}" height="114" fill="{C["bar"]}" stroke="{C["line"]}"/>')
    p.append(t(lx + 16, y2 + 24, s["langs"], 10.5, C["dim"]))
    shown = [l for l in st["languages"] if l["share"] >= 1.0][:5]
    rest = round(100 - sum(l["share"] for l in shown), 1)
    if rest > 0:
        shown.append({"name": s["other"], "color": C["faint"], "share": rest})
    bx, bwid, x = lx + 16, lw - 32, lx + 16
    for l in shown:
        seg = bwid * l["share"] / 100
        p.append(f'<rect x="{x:.1f}" y="{y2 + 36}" width="{max(seg - 2, 1):.1f}" height="8" fill="{l["color"]}"/>')
        x += seg
    for i, l in enumerate(shown):
        cx = bx + (i % 2) * (bwid / 2 + 8)
        cy = y2 + 66 + (i // 2) * 18
        p.append(f'<rect x="{cx:.1f}" y="{cy - 8}" width="8" height="8" fill="{l["color"]}"/>')
        p.append(t(cx + 14, cy, l["name"], 11.5, C["text"]))
        p.append(t(cx + bwid / 2 - 16, cy, fmt_pct(l["share"], lang), 11.5, C["dim"], anchor="end"))
    p.append(t(W - 28, h - 14, f"// {s['sync']} {fmt_date(st['synced'], lang)}", 10.5, C["faint"], anchor="end"))
    title = s["title"].format(total=fmt_num(st["contributions"], lang), active=st["active_days"], streak=streak,
                              busiest=st["busiest_day"]["count"], top=top)
    return doc(h, "".join(p), title)


RING_SECONDS = 48  # one full turn of the contribution ring


@functools.lru_cache(maxsize=None)
def ellipse_walk(cx, cy, rx, ry, steps=1440):
    """Points of an ellipse from its top, clockwise, with the share of arc length up to each one."""
    pts = [(cx + rx * math.sin(2 * math.pi * k / steps), cy - ry * math.cos(2 * math.pi * k / steps))
           for k in range(steps + 1)]
    run = [0.0]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        run.append(run[-1] + math.hypot(x1 - x0, y1 - y0))
    return pts, [v / run[-1] for v in run]


def orbiting(shape, fraction, cx, cy, rx, ry):
    """Wrap shape (drawn around 0,0) so it starts at `fraction` of the ellipse and keeps circling.

    animateMotion moves at constant speed along the path, so the start point is taken by arc length.
    The path is shifted by the start point, which keeps the static position right where SMIL is off.
    """
    pts, share = ellipse_walk(cx, cy, rx, ry)
    k = min(range(len(share)), key=lambda j: abs(share[j] - fraction))
    x0, y0 = pts[k]
    path = (f"M{cx - x0:.1f},{cy - ry - y0:.1f} A{rx},{ry} 0 1,1 {cx - x0:.1f},{cy + ry - y0:.1f} "
            f"A{rx},{ry} 0 1,1 {cx - x0:.1f},{cy - ry - y0:.1f}")
    begin = f"-{fraction * RING_SECONDS:.2f}s"
    fade = 0.4 + 0.6 * (1 - abs(2 * fraction - 1))  # back of the ring (top) dim, front bright
    return (f'<g transform="translate({x0:.1f},{y0:.1f})" opacity="{fade:.2f}">'
            f'<animateMotion dur="{RING_SECONDS}s" begin="{begin}" repeatCount="indefinite" path="{path}"/>'
            f'<animate attributeName="opacity" values="0.4;1;0.4" keyTimes="0;0.5;1" dur="{RING_SECONDS}s" '
            f'begin="{begin}" repeatCount="indefinite"/>{shape}</g>')


def contribution_panel(tx, lang):
    """The year as a tilted ring: one bar per day, height by contributions, back half behind the total."""
    st, r = STATS, tx["ring"]
    days = [c for w in st["weeks"] for c in w]
    first = date.fromisoformat(st["first_day"])
    peak = max(days) or 1
    nonzero = sorted(c for c in days if c > 0)
    q = [nonzero[int(len(nonzero) * f)] for f in (0.25, 0.5, 0.75)] if nonzero else [1, 2, 3]
    greens = C["activity"][1:]
    h = 372
    p = [header("contribution", 6, None)]
    cx, cy, rx, ry = W / 2, 206.0, 300.0, 92.0
    n = len(days)
    p.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx + 18}" ry="{ry + 8}" fill="none" stroke="{C["line"]}"/>')
    p.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none" stroke="{C["frame"]}" stroke-dasharray="2 4"/>')
    # Bars and month labels ride around the ellipse (SMIL animateMotion, which also runs in README
    # images). Each element starts at its own day, sits there for viewers without animation, and
    # fades towards the back of the ring.
    for i, c in enumerate(days):
        if c == 0:
            continue
        hgt = 6 + 86 * math.sqrt(c / peak)
        color = greens[sum(c > v for v in q)]
        shape = (f'<line x1="0" y1="0" x2="0" y2="{-hgt:.1f}" stroke="{color}" stroke-width="2.2"/>'
                 f'<circle cx="0" cy="{-hgt:.1f}" r="1.6" fill="{greens[3]}"/>')
        p.append(orbiting(shape, i / n, cx, cy, rx, ry))
    p.append(t(cx, cy - 4, fmt_num(st["contributions"], lang), 34, greens[3], 700, anchor="middle",
               extra=glow()))
    p.append(t(cx, cy + 18, r["center"], 11, C["dim"], anchor="middle"))
    seen = set()
    for i in range(n):
        d = first + timedelta(days=i)
        if d.day == 1 and d.month not in seen:
            seen.add(d.month)
            label = t(0, 4, r["months"][d.month - 1], 10, C["dim"], anchor="middle")
            p.append(orbiting(label, i / n, cx, cy, rx + 36, ry + 20))
    busiest = st["busiest_day"]
    p.append(spans(28, h - 16, [(r["active"] + " ", C["dim"], 400), (str(st["active_days"]), C["sap"], 700),
                                ("   " + r["busiest"] + " ", C["dim"], 400),
                                (f'{fmt_date(busiest["date"], lang)} ({busiest["count"]})', C["devops"], 700),
                                ("   " + r["note"], C["faint"], 400)], 11.5))
    title = r["title"].format(total=fmt_num(st["contributions"], lang), active=st["active_days"],
                              date=fmt_date(busiest["date"], lang), count=busiest["count"])
    return doc(h, "".join(p), title)


STACK = [
    ("backend", "backend/", [("python", "Python"), ("django", "Django"), ("fastapi", "FastAPI"), ("openjdk", "Java 21"),
                             ("springboot", "Spring Boot"), ("postgresql", "PostgreSQL"), ("redis", "Redis"),
                             ("rabbitmq", "RabbitMQ")]),
    ("sap", "sap-abap-cloud/", [("sap", "ABAP Cloud"), ("eclipseide", "Eclipse ADT")]),
    ("frontend", "frontend/", [("typescript", "TypeScript"), ("react", "React"), ("nextdotjs", "Next.js"),
                               ("tailwindcss", "Tailwind")]),
    ("devops", "devops/", [("docker", "Docker"), ("kubernetes", "Kubernetes"), ("kong", "Kong"),
                           ("githubactions", "GH Actions"), ("linux", "Linux"), ("pytest", "pytest"),
                           ("junit5", "JUnit 5")]),
    ("ai", "ai/", [("claude", "Claude Code"), ("anthropic", "Anthropic API"), ("modelcontextprotocol", "MCP servers")]),
]


def stack_panel(tx):
    gap = 12
    cw = (W - 56 - 4 * gap) / 5
    rows = max(len(items) + len(tx["stack_extra"].get(key, [])) for key, _, items in STACK)
    top = 70
    h = top + 84 + rows * 23
    p = [header("stack", 1, None)]
    for i, (key, folder, items) in enumerate(STACK):
        x = 28 + i * (cw + gap)
        color = C[key]
        p.append(f'<rect x="{x:.1f}" y="{top}" width="{cw:.1f}" height="{h - top - 22}" fill="{C["bar"]}" stroke="{C["line"]}"/>')
        p.append(f'<rect x="{x:.1f}" y="{top}" width="{cw:.1f}" height="3" fill="{color}"/>')
        p.append(t(x + 12, top + 26, folder, 13, color, 700))
        p.append(t(x + 12, top + 43, tx["stack_desc"][key], 10, C["dim"]))
        y = top + 68
        for slug, label in items:
            p.append(icon(slug, x + 12, y - 12, 15))
            p.append(t(x + 34, y, tx.get("labels", {}).get(label, label), 11.5, C["text"]))
            y += 23
        for label in tx["stack_extra"].get(key, []):
            p.append(f'<rect x="{x + 16:.1f}" y="{y - 8}" width="7" height="7" fill="{color}"/>')
            p.append(t(x + 34, y, label, 11.5, C["text"]))
            y += 23
    names = "; ".join(f"{folder.rstrip('/')}: " + ", ".join([tx.get("labels", {}).get(l, l) for _, l in items]
                                                            + tx["stack_extra"].get(key, []))
                      for key, folder, items in STACK)
    return doc(h, "".join(p), f"{tx['stack_title']}. " + names)




PROJECT_META = {
    "ecommerce": ("backend", ["springboot", "fastapi", "postgresql", "rabbitmq", "kong", "kubernetes"]),
    "jobdeck": ("ai", ["python", "anthropic", "sqlite", "gmail"]),
    "pm": ("frontend", ["django", "python", "redis", "nextdotjs", "react"]),
    "lms": ("backend", ["django", "python", "postgresql"]),
}


# The projects panel is cut into slices (top, one image per card, bottom) so that every
# card can be its own link in the README while the slices still read as one framed panel.
# Heights are multiples of the 24 px grid, so the background pattern continues across slices.
PROJ_TOP, PROJ_CARD_H, PROJ_GAP, PROJ_BOTTOM = 72, 152, 16, 12
HALF = W // 2


def slice_doc(w, h, body, title, grid_x=0):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'font-family="{MONO}" role="img" aria-label="{escape(title)}"><title>{escape(title)}</title>'
            f'{defs(grid_x)}<rect width="{w}" height="{h}" fill="{C["screen"]}"/>'
            f'<rect width="{w}" height="{h}" fill="url(#grid)"/>{body}</svg>\n')


def projects_top(tx):
    h = PROJ_TOP
    frame = (f'<path d="M0.5 {h}V0.5H{W - 0.5}V{h}" fill="none" stroke="{C["frame"]}"/>')
    return slice_doc(W, h, frame + header("projects", 2, None), tx["projects_title"])


def projects_bottom():
    h = PROJ_BOTTOM
    frame = f'<path d="M0.5 0V{h - 0.5}H{W - 0.5}V0" fill="none" stroke="{C["frame"]}"/>'
    return slice_doc(W, h, frame, "")


def project_card(key, n, tx):
    """One card plus its share of the panel: the left or right frame edge and the gap below."""
    name, tag, lines = tx["projects"][key]
    track, icons = PROJECT_META[key]
    color = C[track]
    cw, ch = (W - 56 - PROJ_GAP) / 2, PROJ_CARD_H
    h = ch + PROJ_GAP
    right = n % 2 == 1
    x = 28 + cw + PROJ_GAP - HALF if right else 28
    edge = HALF - 0.5 if right else 0.5
    p = [f'<line x1="{edge}" y1="0" x2="{edge}" y2="{h}" stroke="{C["frame"]}"/>',
         f'<rect x="{x:.1f}" y="0.5" width="{cw:.1f}" height="{ch - 1}" fill="{C["bar"]}" stroke="{C["line"]}"/>',
         f'<rect x="{x:.1f}" y="0.5" width="{cw:.1f}" height="3" fill="{color}"/>',
         t(x + 18, 28, "~/projects/", 11, C["dim"]),
         t(x + 18, 50, name, 15.5, C["text"], 700),
         t(x + cw - 18, 28, f"[{tag}]", 11, color, 700, anchor="end")]
    for j, line in enumerate(lines):
        p.append(t(x + 18, 74 + j * 18, line, 11.5, C["dim"]))
    for i, slug in enumerate(icons):
        cx = x + 18 + i * 40
        p.append(f'<rect x="{cx:.1f}" y="{ch - 46}" width="32" height="32" fill="{C["screen"]}" stroke="{C["line"]}"/>')
        p.append(icon(slug, cx + 7, ch - 39, 18))
    text = "".join(l if l.endswith("-") else l + " " for l in lines).strip()  # keep "Echtzeit-Updates" whole
    return slice_doc(HALF, h, "".join(p), f"{name} ({tag}): {text}", grid_x=(-HALF) % 24 if right else 0)


def ai_panel(tx):
    a = tx["ai"]
    color = C["ai"]
    p = [header("ai-engineering", 3, None)]
    top, nh = 72, 160
    widths = [112, 140, 196, 182, 112]
    gap = (W - 56 - sum(widths)) / 4
    xs, x = [], 28.0
    for w in widths:
        xs.append(x)
        x += w + gap

    def node(i, title, human=False):
        x, w = xs[i], widths[i]
        stroke = C["ok"] if human else color
        dash = ' stroke-dasharray="5 4"' if human else ""
        p.append(f'<rect x="{x:.1f}" y="{top}" width="{w}" height="{nh}" fill="{C["bar"]}" stroke="{stroke}"{dash}/>')
        p.append(t(x + 12, top + 26, title, 13, C["ok"] if human else color, 700))
        return x, w

    for i in range(4):
        x1, x2 = xs[i] + widths[i] + 3, xs[i + 1] - 3
        y = top + nh / 2
        p.append(f'<line x1="{x1:.1f}" y1="{y}" x2="{x2 - 5:.1f}" y2="{y}" stroke="{C["dim"]}" stroke-width="1.5"/>'
                 f'<path d="M{x2 - 7:.1f} {y - 4} L{x2:.1f} {y} L{x2 - 7:.1f} {y + 4}" fill="none" '
                 f'stroke="{C["dim"]}" stroke-width="1.5"/>')
    for i, key, lines in ((0, "human", a["human_in"]), (1, "lead", a["lead_sub"]), (4, "human", a["human_out"])):
        x, w = node(i, a[key], human=(key == "human"))
        for j, line in enumerate(lines):
            p.append(t(x + 12, top + 50 + j * 17, line, 11.5, C["dim"]))
    x, w = node(2, a["roles"])
    colw = (w - 24 - 8) / 2
    for j, label in enumerate(a["role_chips"]):
        cx = x + 12 + (j % 2) * (colw + 8)
        cy = top + 40 + (j // 2) * 27
        p.append(f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{colw:.1f}" height="21" fill="{C["screen"]}" stroke="{C["line"]}"/>')
        p.append(t(cx + colw / 2, cy + 14.5, label, 11, C["text"], anchor="middle"))
    x, w = node(3, a["rules"])
    for j, line in enumerate(a["rule_lines"]):
        y = top + 54 + j * 24
        p.append(t(x + 12, y, "[✓]", 11.5, C["ok"], 700))
        p.append(t(x + 42, y, line, 11.5, C["text"]))
    ty, tgap = top + nh + 16, 12
    tw_ = (W - 56 - 2 * tgap) / 3
    for i, (title, lines) in enumerate(a["tiles"]):
        x = 28 + i * (tw_ + tgap)
        p.append(f'<rect x="{x:.1f}" y="{ty}" width="{tw_:.1f}" height="76" fill="{C["bar"]}" stroke="{C["line"]}"/>')
        p.append(f'<rect x="{x:.1f}" y="{ty}" width="3" height="76" fill="{color}"/>')
        p.append(spans(x + 16, ty + 24, [("./", C["dim"], 400), (title, C["text"], 700)], 12.5))
        for j, line in enumerate(lines):
            p.append(t(x + 16, ty + 45 + j * 16, line, 11, C["dim"]))
    return doc(int(ty + 76 + 24), "".join(p), tx["ai_title"])


def certs_panel(tx):
    rows = tx["certs"]
    p = [header("certs", 4, None)]
    y = 84
    for passed, issuer, code, title, status in rows:
        box = "[✓]" if passed else "[ ]"
        p.append(t(28, y, box, 12.5, C["ok"] if passed else C["dim"], 700))
        p.append(t(64, y, issuer, 12.5, C["sap"] if issuer == "SAP" else C["backend"], 700))
        p.append(t(104, y, code, 11.5, C["dim"]))
        p.append(t(178, y, title, 12, C["text"]))
        p.append(t(W - 28, y, status, 11.5, C["ok"] if passed else C["sap"], 700, anchor="end"))
        y += 28
    y += 8
    p.append(f'<line x1="28" y1="{y}" x2="{W - 28}" y2="{y}" stroke="{C["line"]}"/>')
    y += 30
    p.append(t(28, y, tx["langs_label"], 13, C["sap"], 700))
    y += 34
    cw = (W - 56) / 4
    for i, (code, name, level) in enumerate(tx["langs"]):
        x = 28 + i * cw
        p.append(flag(code, x, y - 13))
        p.append(t(x + 34, y - 1, name, 12.5, C["text"], 700))
        p.append(t(x + 34, y + 15, level, 11, C["dim"]))
    return doc(int(y + 34), "".join(p), tx["certs_title"])


def flag(code, x, y, w=24, h=16):
    """Small national flag drawn in SVG, so it looks the same on every system."""
    stripes = {
        "ro": ("v", ["#002B7F", "#FCD116", "#CE1126"]),
        "ru": ("h", ["#FFFFFF", "#0039A6", "#D52B1E"]),
        "de": ("h", ["#000000", "#DD0000", "#FFCE00"]),
    }
    if code in stripes:
        direction, colors = stripes[code]
        parts = []
        for i, col in enumerate(colors):
            if direction == "v":
                parts.append(f'<rect x="{x + i * w / 3:.2f}" y="{y}" width="{w / 3 + 0.2:.2f}" height="{h}" fill="{col}"/>')
            else:
                parts.append(f'<rect x="{x}" y="{y + i * h / 3:.2f}" width="{w}" height="{h / 3 + 0.2:.2f}" fill="{col}"/>')
        body = "".join(parts)
    else:  # United Kingdom
        body = (f'<svg x="{x}" y="{y}" width="{w}" height="{h}" viewBox="0 0 60 30" preserveAspectRatio="xMidYMid slice">'
                '<clipPath id="uk-t"><path d="M30,15 h30 v15 z v15 h-30 z h-30 v-15 z v-15 h30 z"/></clipPath>'
                '<rect width="60" height="30" fill="#012169"/>'
                '<path d="M0,0 L60,30 M60,0 L0,30" stroke="#fff" stroke-width="6"/>'
                '<path d="M0,0 L60,30 M60,0 L0,30" clip-path="url(#uk-t)" stroke="#C8102E" stroke-width="4"/>'
                '<path d="M30,0 v30 M0,15 h60" stroke="#fff" stroke-width="10"/>'
                '<path d="M30,0 v30 M0,15 h60" stroke="#C8102E" stroke-width="6"/></svg>')
    return body + f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="none" stroke="{C["faint"]}" stroke-width="0.8"/>'


# ---------------------------------------------------------------- main


def main():
    ASSETS.mkdir(exist_ok=True)
    written = set()
    for theme, palette in THEMES.items():
        C.clear()
        C.update(palette)
        for lang, tx in TEXT.items():
            outputs = {
                "hero": hero(tx),
                "stack": stack_panel(tx),
                "projects-top": projects_top(tx),
                "projects-bottom": projects_bottom(),
                "ai": ai_panel(tx),
                "certs": certs_panel(tx),
                "stats": stats_panel(tx, lang),
                "contribution": contribution_panel(tx, lang),
            }
            for n, key in enumerate(PROJECT_META):
                outputs[f"project-{key}"] = project_card(key, n, tx)
            for kind, (label, sub) in tx["links"].items():
                outputs[f"link-{kind}"] = link_button(kind, label, sub)
            for name, svg in outputs.items():
                path = ASSETS / f"{name}-{lang}-{theme}.svg"
                path.write_text(svg, encoding="utf-8")
                written.add(path)
    for stale in set(ASSETS.glob("*.svg")) - written:  # panels that no longer exist
        stale.unlink()
    print(f"wrote {len(written)} files to {ASSETS.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
