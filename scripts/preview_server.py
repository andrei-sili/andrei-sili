#!/usr/bin/env python3
"""Live preview of the profile README, rendered by GitHub's own Markdown API.

Rebuilds the panels when scripts/build_profile_assets.py changes and reloads the page
whenever a README or a panel changes. Needs `gh` logged in (for the Markdown API).

Usage: python3 scripts/preview_server.py [port]   then open http://127.0.0.1:8790/
       ?lang=de for the German README, ?theme=light for GitHub's light theme.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
GENERATOR = ROOT / "scripts" / "build_profile_assets.py"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8790
_state = {"built": GENERATOR.stat().st_mtime, "cache": {}}

PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Profile preview</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/github-markdown-css@5/github-markdown-{theme}.css">
<style>
body{{background:{bg};margin:0;font-family:system-ui,sans-serif}}
.bar{{position:sticky;top:0;z-index:2;display:flex;gap:8px;align-items:center;padding:8px 16px;
background:{bg};border-bottom:1px solid {border};font-size:13px;color:{fg}}}
.bar a{{color:{fg};padding:4px 10px;border:1px solid {border};border-radius:6px;text-decoration:none}}
.bar a.on{{background:{border}}}
.bar .msg{{margin-left:auto;opacity:.7}}
.markdown-body{{box-sizing:border-box;max-width:1012px;margin:24px auto;padding:32px;border:1px solid {border};border-radius:6px}}
</style></head><body>
<div class="bar">
<a class="{en}" href="/?lang=en&theme={theme}">EN</a><a class="{de}" href="/?lang=de&theme={theme}">DE</a>
<a class="{dark}" href="/?lang={lang}&theme=dark">dark</a><a class="{light}" href="/?lang={lang}&theme=light">light</a>
<span class="msg">{msg}</span></div>
<article class="markdown-body">{body}</article>
<script>
// GitHub picks a <picture> source by its own theme; mimic that with the dark/light toggle
document.querySelectorAll("picture").forEach(p=>{{const s=p.querySelector('source[media*="dark"]');
const i=p.querySelector("img");if(!s||!i)return;if("{theme}"==="dark")i.src=s.getAttribute("srcset");s.remove();}});
let v="{version}";
setInterval(async()=>{{try{{const r=await fetch("/__version");const n=await r.text();if(n!==v)location.reload();}}catch(e){{}}}},1000);
</script></body></html>"""


def rebuild_if_needed() -> str:
    mtime = GENERATOR.stat().st_mtime
    if mtime != _state["built"]:
        _state["built"] = mtime
        res = subprocess.run([sys.executable, str(GENERATOR)], cwd=ROOT, capture_output=True, text=True)
        return (res.stdout + res.stderr).strip().splitlines()[-1] if (res.stdout or res.stderr) else ""
    return ""


def version() -> str:
    h = hashlib.sha1(usedforsecurity=False)
    for path in sorted([*ROOT.glob("README*.md"), *(ROOT / "assets").glob("*.svg")]):
        h.update(f"{path.name}:{path.stat().st_mtime_ns}".encode())
    return h.hexdigest()[:12]


def render(markdown: str) -> str:
    key = hashlib.sha1(markdown.encode(), usedforsecurity=False).hexdigest()
    if key not in _state["cache"]:
        payload = json.dumps({"text": markdown, "mode": "gfm", "context": "andrei-sili/andrei-sili"})
        res = subprocess.run(["gh", "api", "/markdown", "--input", "-"], input=payload,
                             capture_output=True, text=True, check=True)
        _state["cache"] = {key: res.stdout}
    return _state["cache"][key]


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, format, *args):  # noqa: A002 - quiet access log
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/__version":
            msg = rebuild_if_needed()
            if msg:
                print(msg, flush=True)
            return self._send(version(), "text/plain")
        if url.path in ("/README.md", "/README.de.md"):  # the README's language links
            ref = parse_qs(urlparse(self.headers.get("Referer", "")).query)
            theme = ref.get("theme", ["dark"])[0]
            lang = "de" if url.path.endswith(".de.md") else "en"
            self.send_response(302)
            self.send_header("Location", f"/?lang={lang}&theme={theme}")
            self.end_headers()
            return None
        if url.path in ("/", "/index.html"):
            q = parse_qs(url.query)
            lang = q.get("lang", ["en"])[0]
            theme = q.get("theme", ["dark"])[0]
            readme = ROOT / ("README.de.md" if lang == "de" else "README.md")
            try:
                body, msg = render(readme.read_text(encoding="utf-8")), f"live · {readme.name}"
            except subprocess.CalledProcessError as exc:
                body, msg = f"<pre>{exc.stderr}</pre>", "render failed"
            dark = theme == "dark"
            html = PAGE.format(theme=theme, lang=lang, body=body, msg=msg, version=version(),
                               bg="#0d1117" if dark else "#ffffff", fg="#e6edf3" if dark else "#1f2328",
                               border="#30363d" if dark else "#d0d7de",
                               en="on" if lang == "en" else "", de="on" if lang == "de" else "",
                               dark="on" if dark else "", light="" if dark else "on")
            return self._send(html, "text/html; charset=utf-8")
        return super().do_GET()

    def _send(self, text: str, ctype: str):
        data = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    print(f"profile preview on http://127.0.0.1:{PORT}/", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
