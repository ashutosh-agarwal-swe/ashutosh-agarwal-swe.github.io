#!/usr/bin/env python3
"""Static site verification for the landing v3 build of ashutoshagarwal.ca."""

from html.parser import HTMLParser
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys

SITE_DIR = Path(__file__).resolve().parent.parent
ERRORS = []


def check(condition: bool, msg: str) -> None:
    if not condition:
        ERRORS.append(msg)


class TagCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs = []
        self.srcs = []
        self.srcsets = []
        self.ids = set()
        self.json_ld = []
        self._in_json_ld = False
        self._buf = []

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        if attr_map.get("href"):
            self.hrefs.append(attr_map["href"])
        if attr_map.get("src"):
            self.srcs.append(attr_map["src"])
        if attr_map.get("srcset"):
            self.srcsets.append(attr_map["srcset"])
        if attr_map.get("poster"):
            self.srcs.append(attr_map["poster"])
        if attr_map.get("data-src"):
            self.srcs.append(attr_map["data-src"])
        if "id" in attr_map:
            self.ids.add(attr_map["id"])
        if tag == "script" and attr_map.get("type") == "application/ld+json":
            self._in_json_ld = True
            self._buf = []

    def handle_data(self, data):
        if self._in_json_ld:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._in_json_ld:
            self._in_json_ld = False
            self.json_ld.append("".join(self._buf).strip())


def local_target(ref: str) -> Path | None:
    if ref == "/" or ref.startswith(("#", "http://", "https://", "mailto:", "data:")):
        return None
    return SITE_DIR / ref.split("#")[0].split("?")[0].lstrip("/")


def main() -> int:
    required = [
        "index.html", "404.html", "CNAME", ".nojekyll", "robots.txt", "sitemap.xml",
        "favicon.svg", "favicon.ico", "og-image.png",
        "contact/ashutosh-agarwal.vcf", "resume/Ashutosh-Agarwal-Resume.pdf",
        "fonts/Inter-Regular.woff2", "fonts/Inter-Medium.woff2",
        "fonts/Inter-SemiBold.woff2", "fonts/Inter-Bold.woff2",
        "fonts/JetBrainsMono-Variable.ttf",
        "media/screenside-clip-poster.jpg", "media/screenside-clip-poster.webp",
        "media/draftboard-clip-poster.jpg", "media/draftboard-clip-poster.webp",
        "media/coastwise-still.jpg", "media/coastwise-still.webp",
        "media/screenside-clip.mp4", "media/screenside-clip.webm",
        "media/draftboard-clip.mp4", "media/draftboard-clip.webm",
    ]
    for rel in required:
        check((SITE_DIR / rel).is_file(), f"Missing required file: {rel}")

    check(not (SITE_DIR / "coastwise").exists(), "Collision: site/coastwise/ must not exist")
    check(not (SITE_DIR / "_og.html").exists(), "Temporary OG source _og.html must not ship")
    gifs = list(SITE_DIR.rglob("*.gif"))
    check(not gifs, "Unused GIF files present: " + ", ".join(str(p.relative_to(SITE_DIR)) for p in gifs))

    index_text = (SITE_DIR / "index.html").read_text(encoding="utf-8")
    p404_text = (SITE_DIR / "404.html").read_text(encoding="utf-8")
    parser = TagCollector()
    parser.feed(index_text)
    parser_404 = TagCollector()
    parser_404.feed(p404_text)

    for ref in parser.hrefs + parser.srcs + parser.srcsets + parser_404.hrefs + parser_404.srcs:
        target = local_target(ref)
        if target is None:
            continue
        check(target.is_file(), f"Broken local reference: {ref}")

    # JS string media paths
    for ref in re.findall(r'"(media/[^"]+)"', index_text):
        check((SITE_DIR / ref).is_file(), f"Broken media path in script: {ref}")

    check('rel="canonical" href="https://ashutoshagarwal.ca/"' in index_text, "Missing canonical link")
    check('http-equiv="Content-Security-Policy"' in index_text, "Missing CSP meta in index.html")
    check('http-equiv="Content-Security-Policy"' in p404_text, "Missing CSP meta in 404.html")
    check("connect-src 'none'" in index_text, "CSP should keep connect-src none")
    check('property="og:image" content="https://ashutoshagarwal.ca/og-image.png"' in index_text, "Missing OG image tag")
    check('name="twitter:card"' in index_text, "Missing Twitter card tag")
    check('name="twitter:image"' in index_text, "Missing Twitter image tag")
    check(len(parser.json_ld) == 1, "Missing JSON-LD Person block")
    if parser.json_ld:
        data = json.loads(parser.json_ld[0])
        check(data.get("@type") == "Person" and data.get("name") == "Ashutosh Agarwal", "Invalid JSON-LD Person")
    check("skip-link" in index_text and "main" in parser.ids, "Missing WCAG skip-to-content link")
    for req_id in ("themeToggle", "copyEmailBtn", "chartToggle", "atlasGrid", "projectDossier", "heroVideo"):
        check(req_id in parser.ids, f"Missing interactive element id: {req_id}")
    check('id="themeToggle"' in index_text and "aria-pressed" in index_text, "Theme toggle missing aria-pressed")
    check('localStorage.getItem("aa-theme")' in index_text, "Missing no-flash theme bootstrap")
    check("prefers-reduced-motion" in index_text, "Missing reduced-motion support")
    check('data-theme="light"' in index_text, "Default theme should be light")

    check("Source-available (AGPL-3.0 + commercial)" in index_text, "Missing Draftboard source-available licence")
    check("Custom WebGL2 renderer" in index_text, "Missing Coastwise Custom WebGL2 renderer")
    check("Play-tested by 3 outside testers." in index_text, "Missing Coastwise play-test fact")
    check("Play-tested by 3 outside testers from first-year engineering, theatre production and international business." in index_text, "Missing full Coastwise play-test fact")
    check("(v1.3.0)" in index_text and "1.2.0" not in index_text, "Coastwise version must be v1.3.0")
    check(index_text.count("Reviewed by a theatre production student.") == 2, "Missing Draftboard review fact on card or dossier")
    check("In development (targeting Steam)" in index_text, "Missing Slackwater status")
    canonical_ai = [
        "Built with AI-assisted development (coding fixes, security and optimization).",
        "Written with AI assistance; directed, reviewed, and tested by me, then reviewed by a theatre production student.",
        "Built by AI; reviewed and tested by me, then play-tested by 3 outside testers.",
        "About 90% built by AI; directed, reviewed, and tested by me.",
        "Written by me; AI used for review and debugging.",
        "Built with AI-assisted development: I directed the design, then tested, debugged and tuned it on real hardware.",
    ]
    for line in canonical_ai:
        check(line in index_text, f"Missing canonical AI authorship line: {line}")
    check(("~" + "90%") not in index_text and ("AI-" + "built") not in index_text, "Stale Slackwater AI wording remains")
    check(("tuned " + "them") not in index_text and ("debugged," + " and") not in index_text, "Stale ESP32 AI wording remains")
    check("https://ashutoshagarwal.ca/coastwise/" in index_text, "Missing Coastwise route link")

    banned_re = re.compile(
        r"Dice Duel|Carleton|co-op|\bcoop\b|C\+\+|MATLAB|\bCAF\b|clearance|\brank\b|fonts\.googleapis|fonts\.gstatic|" + "1A" + "9496",
        re.IGNORECASE,
    )
    phone_re = re.compile(r"\b\d{3}[-.\s]\d{3}[-.\s]\d{4}\b")
    text_files = []
    for ext in ("*.html", "*.vcf", "*.xml", "*.txt", "*.svg", "*.css", "*.js", "*.md"):
        text_files.extend(SITE_DIR.rglob(ext))
    for path in text_files:
        if path.name in ("OFL.txt", "NOTICE.txt"):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        m = banned_re.search(text)
        if m is not None:
            ERRORS.append(f"Banned term '{m.group(0)}' found in {path.relative_to(SITE_DIR)}")
        if phone_re.search(text):
            ERRORS.append(f"Phone-like number found in {path.relative_to(SITE_DIR)}")

    pdf_path = SITE_DIR / "resume" / "Ashutosh-Agarwal-Resume.pdf"
    if shutil.which("pdfinfo"):
        info = subprocess.check_output(["pdfinfo", str(pdf_path)], text=True)
        m_pages = re.search(r"Pages:\s+(\d+)", info)
        check(m_pages is not None and int(m_pages.group(1)) == 2, "Expected 2-page resume PDF")
    if shutil.which("pdftotext"):
        pdf_text = subprocess.check_output(["pdftotext", str(pdf_path), "-"], text=True)
        check(phone_re.search(pdf_text) is None, "Phone number found in web resume PDF")

    sitemap_text = (SITE_DIR / "sitemap.xml").read_text(encoding="utf-8")
    check("https://ashutoshagarwal.ca/" in sitemap_text, "Sitemap missing root URL")
    check("https://ashutoshagarwal.ca/coastwise/" in sitemap_text, "Sitemap missing /coastwise/ URL")
    check((SITE_DIR / "CNAME").read_text(encoding="utf-8").strip() == "ashutoshagarwal.ca", "CNAME mismatch")

    if ERRORS:
        print("FAIL — verification found issues:")
        for e in ERRORS:
            print("  -", e)
        return 1
    print("PASS — all static, SEO, AEO, CSP, PDF, and compliance checks succeeded.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
