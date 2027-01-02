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
    check("connect-src https://cloudflareinsights.com;" in index_text, "CSP connect-src should allow only Cloudflare Web Analytics")
    check("script-src 'self' 'unsafe-inline' https://static.cloudflareinsights.com;" in index_text, "CSP script-src should allow only self and Cloudflare beacon")
    check(index_text.count("static.cloudflareinsights.com/beacon.min.js") == 1, "Expected exactly one Cloudflare Web Analytics beacon")
    check("zero cookies, analytics" not in index_text, "Privacy note must not claim no analytics")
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
    check("3D shipping game that runs in your browser. Play-tested by 3 outside testers." in index_text, "Missing product-only Coastwise card description")
    check(re.search(r"custom WebGL2 renderer|procedural (?:3D |models)|zero runtime libraries", index_text, re.IGNORECASE) is None, "Coastwise copy must remain product-only")
    # Jan 1, 2027: the theatre-student review and the play-test fact are plain description facts again.
    check("theatre production student" not in index_text, "Draftboard review fact should be on LinkedIn only")
    check("Play-tested by 3 outside testers." in index_text, "Missing Coastwise play-test fact")
    # Jan 2, 2027: Coastwise version numbers removed (the repo moves on; MIT stays).
    check(re.search(r"\bv?1\.\d+\.\d+\b", index_text) is None, "Coastwise version number must not appear")
    check("In development (targeting Steam)" in index_text, "Missing Slackwater status")

    # Jan 1, 2027: all AI lines removed from the landing site.
    visible = re.sub(r"<style\b.*?</style>", " ", index_text, flags=re.S | re.IGNORECASE)
    ai_patterns = [
        r"\bAI\b", r"\bA\.I\.", r"AI-", r"How it was built", r"Written by me", r'written-badge"',
        r'class="project-ai"', r'class="ai-note"', r"dossierAi", r"\bai:",
    ]
    for pat in ai_patterns:
        m = re.search(pat, visible, re.IGNORECASE if pat != 'written-badge"' else 0)
        if m is not None:
            ERRORS.append(f"AI wording or AI element remains in index.html: {m.group(0)!r}")
    for old in ("Built with AI-assisted development", "Written with AI assistance", "Built by AI", "About 90% built by AI", "Vanilla JavaScript", "Plain JavaScript"):
        check(old.lower() not in index_text.lower(), f"Old AI or hand-coded wording remains: {old}")

    # Jan 1, 2027: Kit Tracker is finished.
    kit_desc = "Command-line Java equipment tracker on linked lists written from scratch; saves to and loads from a file, with 41 JUnit 5 tests run by GitHub Actions."
    check(index_text.count(kit_desc) >= 2, "Kit Tracker description missing from the card or the chart data")
    check("in progress" not in index_text.lower(), "'in progress' remains on the landing site")
    for tag in ("JUnit 5", "GitHub Actions"):
        check(tag in index_text, f"Missing Kit Tracker tag: {tag}")

    # Jan 1, 2027: privacy sentence; never name PIPEDA or the Privacy Act.
    privacy = "Designed around data-minimization principles consistent with Privacy Commissioner guidance on privacy by design."
    check(index_text.count(privacy) == 1, "Privacy-by-design sentence must appear exactly once in index.html")
    chart_screenside = index_text.split('"screenside": {', 1)[-1].split('"draftboard": {', 1)[0]
    check(chart_screenside.count(privacy) == 1, "Privacy-by-design sentence must be in the Screenside chart details")
    site_text_all = index_text + p404_text
    check("pipeda" not in site_text_all.lower(), "PIPEDA must not be named")
    check("privacy act" not in site_text_all.lower(), "Privacy Act must not be named")
    check("https://ashutoshagarwal.ca/coastwise/" in index_text, "Missing Coastwise route link")

    # Jan 1, 2027 v2: interactive Kit Tracker demo, filter buttons, Screenside link-out, no storage in demo
    check('id="kit-tracker-demo"' in index_text and 'id="ktInput"' in index_text and 'id="ktReset"' in index_text, "Missing Kit Tracker interactive demo elements")
    check("Interactive demo (simulated in JavaScript; the real app is Java:" in index_text, "Kit Tracker demo must be clearly labelled simulated")
    check('id="ktLive" aria-live="polite"' in index_text, "Kit Tracker demo missing scoped aria-live region")
    demo_js_start = index_text.find("// Kit Tracker interactive CLI demo")
    check(demo_js_start != -1, "Missing Kit Tracker demo script section")
    if demo_js_start != -1:
        demo_js = index_text[demo_js_start:]
        check(re.search(r"\b(?:localStorage|sessionStorage)\s*[.\[]|\bdocument\.cookie\b", demo_js) is None, "Kit Tracker demo must not use localStorage, sessionStorage, or cookies")
    for fcat in ("all", "java", "javascript", "hardware"):
        check(f'data-filter="{fcat}"' in index_text, f"Missing project filter button: {fcat}")
    check(index_text.count('class="filter-btn"') == 4, "Expected 4 project filter buttons")
    check(len(re.findall(r'class="filter-btn"[^>]+aria-pressed="(true|false)"', index_text)) == 4, "All 4 filter buttons must have aria-pressed")
    check('id="screenside-try"' in index_text and "<iframe" not in index_text.lower(), "Expected static Screenside link-out card without iframe")
    # Ensure no unjustified third-party URLs in index.html
    allowed_hosts = ("ashutoshagarwal.ca", "screenside.ca", "draftboard.screenside.ca", "github.com", "www.linkedin.com", "schema.org", "www.w3.org", "static.cloudflareinsights.com", "cloudflareinsights.com")
    for url in re.findall(r"https?://([^/\"'\s<>;]+)", index_text):
        check(url in allowed_hosts, f"Unexpected external host in index.html: {url}")

    # Jan 1, 2027 v2 (steering): timeline, skill highlighting, progressive scroll reveal, copy-email fallback
    check('id="experience"' in index_text and index_text.count('class="tl-trigger"') == 4, "Expected 4 clickable experience/education timeline items")
    check(len(re.findall(r'class="tl-trigger"[^>]+aria-expanded="(true|false)"', index_text)) == 4, "All 4 timeline buttons must have aria-expanded")
    check('@media screen and (prefers-reduced-motion: no-preference)' in index_text and 'html.reveal-enabled .reveal { opacity: 0;' in index_text and 'html.js .reveal, .reveal { opacity: 1 !important;' in index_text, "Scroll reveal must require JS and turn off under prefers-reduced-motion")
    check(re.search(r'if \(!\("IntersectionObserver" in window\)\) return;[\s\S]*?setTimeout\([\s\S]*?root\.classList\.remove\("reveal-enabled"\);[\s\S]*?\}, 1500\);', index_text) is not None, "Scroll reveal must require IntersectionObserver and have a 1.5 s fallback timeout")
    check(re.search(r'@media print\s*\{[^}]*\.reveal[^}]*opacity:\s*1\s*!important;', index_text) is not None, "All scroll-reveal content must be visible when printing")
    check("showCurrent();" in index_text and 'addEventListener("hashchange", showCurrent)' in index_text, "In-view and hash-linked content must be revealed synchronously")
    check("noanim" not in index_text, "Preview-only animation controls must not ship")
    expanded_timeline = re.findall(r'<button class="tl-trigger"[^>]*aria-expanded="true"[^>]*>', index_text)
    check([re.search(r'aria-controls="([^"]+)"', tag).group(1) for tag in expanded_timeline] == ["tl-panel-2", "tl-panel-3"], "Only the two Special Projects Officer roles must be expanded initially")
    check('<ul class="tl-panel tl-always" id="tl-preview-1">' in index_text and index_text.count("Onboard cadets to Cadet365") == 1 and index_text.find("Onboard cadets to Cadet365") < index_text.find('id="tl-panel-1"'), "Technology Officer's first bullet must remain outside its collapsible panel")
    check("[Demo: sample data added:" in index_text, "Missing demo sample-data note")
    check(">Popular Screenside tools</h3>" in index_text, "Missing Popular Screenside tools heading")
    check(index_text.find("</section>", index_text.find('id="experience"')) < index_text.find('id="contact"') and index_text.find('id="contact"') != -1, "Contact band must follow the Experience timeline")
    check("html.js .tl-panel[hidden]" in index_text, "Timeline hiding must depend on JavaScript")
    check(re.search(r'(?m)^\s*\.reveal\s*\{\s*opacity:\s*0', index_text) is None, "Content must not be hidden without JS (.reveal opacity:0 without html.js)")
    check(re.search(r"skill-chip|skill-bar|skill-match|skill-dimmed|PORT_SKILLS|pinnedSkill|data-skills?", index_text) is None, "Removed skill highlighting must not remain")
    check('el.classList.toggle("port-dimmed", !match)' in index_text and ".port-node.port-dimmed" in index_text, "Project filters must keep chart synchronization")
    check('id="toast" role="status" aria-live="polite"' in index_text and 'fallbackCopy' in index_text, "Copy-email must have aria-live confirmation and clipboard fallback")
    check(re.search(r"Protected\s+[AB]|Reliability\s+status", index_text, re.IGNORECASE) is None, "Must not mention Reliability or Protected A/B")

    # Dec 31, 2026: Screenside Signals must not appear as a founder role anywhere on the site.
    founder_re = re.compile(r"founder", re.IGNORECASE)
    for path in sorted(SITE_DIR.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in (".html", ".vcf", ".xml", ".txt", ".svg", ".css", ".js", ".md", ".json"):
            continue
        if founder_re.search(path.read_text(encoding="utf-8", errors="ignore")):
            ERRORS.append(f"Founder wording found in {path.relative_to(SITE_DIR)}")
    if shutil.which("pdftotext"):
        resume_text = subprocess.check_output(["pdftotext", str(SITE_DIR / "resume" / "Ashutosh-Agarwal-Resume.pdf"), "-"], text=True)
        if founder_re.search(resume_text):
            ERRORS.append("Founder wording found in resume/Ashutosh-Agarwal-Resume.pdf")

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
        check(m_pages is not None and int(m_pages.group(1)) == 1, "Expected 1-page resume PDF (Software web v3.6)")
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
