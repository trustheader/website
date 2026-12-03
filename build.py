"""Static generator for trustheader.app.

Composes the body fragments in pages/ into shared/base.html and writes site/,
plus the SEO surface a generator would otherwise give us: canonical URLs, Open
Graph and Twitter cards, JSON-LD, sitemap.xml, robots.txt and llms.txt.

Stdlib only, deliberately. There is nothing here worth a dependency, and a
dependency is something that has to be pinned, patched and reviewed forever.

Run:  uv run --locked python build.py
"""

from __future__ import annotations

import html
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

SITE_URL = "https://trustheader.app"
SITE_NAME = "TrustHeader"
LOCALE = "en_GB"
LANG = "en-GB"
OG_IMAGE = f"{SITE_URL}/assets/og-trustheader.png"

# Tracker, m7kni's self-hosted analytics. No inline stub: t.js defines
# window.tracker itself and this site fires no custom events, so the queue-stub
# the upstream install snippet carries would only be dead code and an
# unnecessary CSP surface. The 404 page gets the `data-404` variant so Tracker
# records the broken URL as a 404 event. See headers() for the matching
# script-src/connect-src grant - this is the one script the CSP allows.
TRACKER_SITE_KEY = "pb_live_example"
TRACKER_TAG = (
    f'<script defer data-site="{TRACKER_SITE_KEY}" '
    'src="https://analytics.example.invalid/t.js"></script>'
)
TRACKER_TAG_404 = (
    f'<script defer data-site="{TRACKER_SITE_KEY}" data-404 '
    'src="https://analytics.example.invalid/t.js"></script>'
)

INDEXABLE = "index, follow, max-snippet:-1, max-image-preview:large"
NOT_INDEXABLE = "noindex, nofollow"

# Single space inside the braces, always. A looser pattern would start matching
# CSS and JS that happens to double a brace.
SLOT = re.compile(r"\{\{ ([a-z_]+) \}\}")


def render(template: str, values: dict[str, str]) -> str:
    """Fill every {{ slot }}. Unknown slot -> KeyError, never a silent gap.

    Substitution is single-pass: a replacement value is emitted as-is and is
    never rescanned, so page copy containing braces cannot inject a slot.
    """

    def swap(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in values:
            raise KeyError(f"template slot {{{{ {name} }}}} has no value")
        return values[name]

    return SLOT.sub(swap, template)


def load_pages(root: Path) -> list[dict]:
    manifest = tomllib.loads((root / "pages.toml").read_text(encoding="utf-8"))
    return manifest["page"]


def sitemap(pages: list[dict], site_url: str) -> str:
    root = Path(__file__).resolve().parent
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for page in pages:
        if not page.get("index", True):
            continue
        command = ["git", "log", "-1", "--format=%cs"]
        if source := page.get("source"):
            command.extend(["--", f"pages/{source}"])
        lastmod = subprocess.run(
            command,
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        if not lastmod:
            raise RuntimeError(f"no Git date for sitemap page {page['url']}")
        lines.append("  <url>")
        lines.append(f"    <loc>{html.escape(site_url + page['url'])}</loc>")
        lines.append(f"    <lastmod>{lastmod}</lastmod>")
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


# https://contentsignals.org/ - a robots.txt extension declaring what a crawler
# may do with what it fetches, as distinct from whether it may fetch at all.
# Permissive fleet-wide, matching the sibling sites.
CONTENT_SIGNAL = "Content-Signal: search=yes, ai-input=yes, ai-train=yes"

# Named explicitly as well as covered by the wildcard. Per RFC 9309 a crawler
# that has its own group reads ONLY that group - the wildcard's Allow and its
# Content-Signal never reach it - so every directive has to be repeated rather
# than inherited. Keep in step with the sibling sites' lists.
AI_CRAWLERS = (
    "GPTBot",
    "ChatGPT-User",
    "OAI-SearchBot",
    "ClaudeBot",
    "Claude-Web",
    "anthropic-ai",
    "Google-Extended",
    "Applebot-Extended",
    "Meta-ExternalAgent",
    "PerplexityBot",
    "CCBot",
    "Amazonbot",
    "Bytespider",
)


def robots(site_url: str) -> str:
    groups = [f"User-agent: *\nAllow: /\n{CONTENT_SIGNAL}"]
    groups += [f"User-agent: {agent}\nAllow: /\n{CONTENT_SIGNAL}" for agent in AI_CRAWLERS]
    return "\n\n".join(groups) + f"\n\nSitemap: {site_url}/sitemap.xml\n"


def headers() -> str:
    """The _headers file Workers Static Assets reads from the assets root.

    This is the ONLY place response headers are set: the site is assets-only
    and has no Worker script to set them in code. A rule block's lines must be
    indented and comments must stay flush left - an indented comment is parsed
    as a header.

    The CSP is as tight as this page can be while running the two analytics
    scripts it carries. `style-src 'self'` still holds unrelaxed: every style
    lives in a stylesheet and every SVG is inline markup rather than an <img>
    or a background.

    `script-src` names three things and each is load-bearing:

      'self'                            /cdn-cgi/zaraz/i.js and the s.js it
                                        pulls in, both same-origin.
      'unsafe-inline'                   Zaraz's loader appends a <script> whose
                                        body it sets with innerHTML. It copies a
                                        nonce only from an existing
                                        script[nonce], and a static-assets site
                                        emits none, so there is no hash or nonce
                                        route to this - it is 'unsafe-inline' or
                                        no Zaraz. This is the one real cost of
                                        having GA4 here and it was taken
                                        deliberately.
      analytics.example.invalid        the Tracker tracker.

    `script-src-attr 'none'` claws back most of what 'unsafe-inline' gives
    away. A bare `script-src` governs inline <script> elements AND inline event
    handler attributes, so 'unsafe-inline' would otherwise re-permit
    `onclick="..."` across the site. Naming script-src-attr separately blocks
    every handler attribute while leaving Zaraz's injected element allowed. A
    browser too old to know the directive falls back to script-src, which is
    the behaviour without it, so it costs nothing.

    `connect-src` carries 'self' for Zaraz's /cdn-cgi/zaraz/t beacon and the
    collector for Tracker' own events. Nothing else may load and no other origin
    may be connected to.

    RFC 8288 Link relations for agent discovery. `describedby` is the one
    relation of the four agent-readiness checkers accept that is true here:
    api-catalog, service-desc and service-doc all promise an API this domain
    does not have. Content-Signal repeats robots.txt for a crawler that never
    fetches it.
    """
    return (
        "/*\n"
        "  Content-Security-Policy: default-src 'none'; style-src 'self'; "
        "img-src 'self'; font-src 'self'; manifest-src 'self'; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'; "
        "script-src 'self' 'unsafe-inline' https://analytics.example.invalid; "
        "script-src-attr 'none'; "
        "connect-src 'self' https://analytics.example.invalid\n"
        "  Referrer-Policy: strict-origin-when-cross-origin\n"
        "  X-Content-Type-Options: nosniff\n"
        "  Permissions-Policy: geolocation=(), camera=(), microphone=(), "
        "payment=(), usb=(), interest-cohort=()\n"
        "  Cross-Origin-Opener-Policy: same-origin\n"
        '  Link: </llms.txt>; rel="describedby"; type="text/plain", '
        '</sitemap.xml>; rel="sitemap"\n'
        f"  {CONTENT_SIGNAL}\n"
        "\n"
        "# Content-addressed by name rather than by hash, so these are cached for\n"
        "# a day rather than a year. A font or a token file changing is a deploy,\n"
        "# and a deploy that nobody sees for a year is worse than one extra fetch.\n"
        "/fonts/*\n"
        "  Cache-Control: public, max-age=86400\n"
        "/styles/*\n"
        "  Cache-Control: public, max-age=86400\n"
    )


def llms_txt(pages: list[dict], site_url: str) -> str:
    """An llms.txt index: an H1, a blockquote summary, then a link list.

    Written from the same manifest that drives the sitemap, so the two cannot
    disagree about what is published.

    The claims here are deliberately the same shape as the ones the page makes:
    what is implemented, and what is not yet. A model summarising this file is
    the most likely thing to turn "in development" into "available".
    """
    lines = [
        f"# {SITE_NAME}",
        "",
        (
            "> TrustHeader is an email-security reporting and posture platform for"
            " DMARC aggregate reports, DMARC failure reports and SMTP TLS reports."
            " It archives the original payload, parses and normalises report"
            " detail, enriches observed sending sources, and exposes report data"
            " through an authenticated API. It also serves hosted MTA-STS policy"
            " files and accepts TLS reports over HTTPS."
        ),
        "",
        (
            "TrustHeader is under active development and is not generally"
            " available. Its repository is private. The site linked below is a"
            " marketing page; there is no signup, no trial and no pricing."
        ),
        "",
        (
            "Two things the product deliberately does NOT claim, and which a"
            " summary must not add: reports are observations from participating"
            " reporters, so silence never proves a domain is healthy; and a check"
            " that could not run is reported as skipped and excluded from the"
            " score, never counted as a pass."
        ),
        "",
        "## Pages",
        "",
    ]
    for page in pages:
        if not page.get("index", True):
            continue
        lines.append(f"- [{page['title']}]({site_url}{page['url']}): {page['description']}")
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append("- Published by M7KNI Ltd (https://m7kni.com/), company number 17385187.")
    lines.append(
        "- Assessment coverage: DMARC, SPF, DKIM, DNSSEC, MX hygiene, MTA-STS,"
        " TLS reporting, DANE and BIMI."
    )
    lines.append(
        "- The platform is licensed under the GNU Affero General Public License, version 3."
    )
    return "\n".join(lines) + "\n"


def _read_parts(root: Path, names: list[str], subdir: str, suffix: str) -> str:
    return "\n".join(
        (root / subdir / f"{name}{suffix}").read_text(encoding="utf-8") for name in names
    )


def build(root: Path) -> None:
    site = root / "site"
    if site.exists():
        shutil.rmtree(site)
    site.mkdir(parents=True)

    shutil.copytree(root / "static", site, dirs_exist_ok=True)

    base = (root / "shared" / "base.html").read_text(encoding="utf-8")
    header = (root / "shared" / "header.html").read_text(encoding="utf-8")
    footer = (root / "shared" / "footer.html").read_text(encoding="utf-8")
    pages = load_pages(root)

    for page in pages:
        indexable = page.get("index", True)
        chrome = page.get("chrome", True)

        jsonld = "\n".join(
            f'<script type="application/ld+json">\n{block}\n</script>'
            for block in (
                (root / "shared" / "jsonld" / f"{name}.json").read_text(encoding="utf-8").strip()
                for name in page.get("jsonld", [])
            )
        )
        scripts = "\n".join(
            f'<script src="/js/{name}.js" defer></script>' for name in page.get("scripts", [])
        )

        values = {
            "lang": LANG,
            "title": html.escape(page["title"]),
            "description": html.escape(page["description"]),
            "canonical": html.escape(SITE_URL + page["url"]),
            "robots": INDEXABLE if indexable else NOT_INDEXABLE,
            "site_name": SITE_NAME,
            "locale": LOCALE,
            "og_image": OG_IMAGE,
            "head_extra": _read_parts(root, page.get("head", []), "shared/head", ".html"),
            "jsonld": jsonld,
            "analytics": TRACKER_TAG_404 if page["output"] == "404.html" else TRACKER_TAG,
            "header": header if chrome else "",
            "footer": footer if chrome else "",
            "scripts": scripts,
        }

        # Two-stage. The body is rendered against the same values FIRST, then
        # inserted. render() never rescans a substituted value - page copy must
        # not be able to inject a slot - so a slot inside a page body would
        # otherwise ship as literal braces.
        values["body"] = render(
            (root / "pages" / page["source"]).read_text(encoding="utf-8"), values
        )

        destination = site / page["output"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(render(base, values), encoding="utf-8")

    (site / "sitemap.xml").write_text(sitemap(pages, SITE_URL), encoding="utf-8")
    (site / "robots.txt").write_text(robots(SITE_URL), encoding="utf-8")
    (site / "llms.txt").write_text(llms_txt(pages, SITE_URL), encoding="utf-8")
    (site / "_headers").write_text(headers(), encoding="utf-8")

    print(f"built {len(pages)} pages into {site}")


if __name__ == "__main__":
    build(Path(__file__).resolve().parent)
