"""Assertions about the BUILT site.

Everything here pins something a well-meaning edit breaks silently: a design
decision that has a reason, a policy that is only visible in one file, or a
pairing between two files that has to stay in step.
"""

from __future__ import annotations

import re
import sys
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import build  # noqa: E402

SITE = ROOT / "site"


def setUpModule():
    build.build(ROOT)


def read(relative: str) -> str:
    return (SITE / relative).read_text(encoding="utf-8")


def manifest() -> list[dict]:
    return tomllib.loads((ROOT / "pages.toml").read_text(encoding="utf-8"))["page"]


class TestEveryPage(unittest.TestCase):
    def test_head_matches_the_manifest(self):
        for page in manifest():
            with self.subTest(page=page["url"]):
                html = read(page["output"])
                canonical = build.SITE_URL + page["url"]
                self.assertIn(f'<link rel="canonical" href="{canonical}">', html)
                self.assertIn(f'<meta property="og:url" content="{canonical}">', html)
                expected = build.INDEXABLE if page.get("index", True) else build.NOT_INDEXABLE
                self.assertIn(f'<meta name="robots" content="{expected}">', html)

    def test_no_unfilled_slots(self):
        for page in manifest():
            with self.subTest(page=page["url"]):
                self.assertNotRegex(read(page["output"]), r"\{\{ [a-z_]+ \}\}")

    def test_og_image_is_absolute(self):
        """Relative OG images are not resolved by most unfurlers; the card
        simply does not appear and nothing reports why."""
        self.assertTrue(build.OG_IMAGE.startswith("https://"))
        for page in manifest():
            with self.subTest(page=page["url"]):
                self.assertIn(f'content="{build.OG_IMAGE}"', read(page["output"]))

    def test_every_image_has_an_alt_attribute(self):
        for page in manifest():
            for tag in re.findall(r"<img\b[^>]*>", read(page["output"])):
                with self.subTest(page=page["url"], tag=tag):
                    self.assertIn("alt=", tag)


class TestNoDeadLinks(unittest.TestCase):
    def test_no_placeholder_hrefs(self):
        """The design was drawn with href="#" on the buttons and the footer
        links. Those surfaces are removed, not stubbed — a `#` link left behind
        is a control that looks live and does nothing."""
        for page in manifest():
            with self.subTest(page=page["url"]):
                self.assertNotIn('href="#"', read(page["output"]))

    def test_in_page_anchors_have_targets(self):
        html = read("index.html")
        targets = set(re.findall(r'\bid="([^"]+)"', html))
        for href in re.findall(r'href="[^"]*#([^"]+)"', html):
            with self.subTest(anchor=href):
                self.assertIn(href, targets)


class TestDesignSystemRules(unittest.TestCase):
    """Rules that come from the m7kni design system, not from this page."""

    def test_the_m7kni_wordmark_is_never_filtered(self):
        """Inverting the wordmark turns its jade dot pink. The design system
        ships a -reversed variant for dark surfaces instead. The header's
        backdrop-filter is the one sanctioned use of a filter on this site."""
        css = read("styles/trustheader.css")
        body = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        # `backdrop-filter` is the sanctioned one and is excluded by the
        # leading [^-\w]: it blurs what is BEHIND the header and cannot touch
        # the wordmark, which is in the footer. Any other filter can.
        offenders = [
            line.strip()
            for line in body.splitlines()
            if re.search(r"(^|[^-\w])filter\s*:", line)
        ]
        self.assertEqual(offenders, [], "a filter declaration appeared outside backdrop-filter")
        self.assertIn("backdrop-filter: blur(8px);", body)

    def test_the_footer_uses_the_no_tld_wordmark(self):
        """m7kni is under a standing no-cross-advertising rule, so the .io and
        .com wordmarks must not appear on a product site."""
        html = read("index.html")
        self.assertIn("/assets/logo-m7kni-plain.svg", html)
        self.assertNotIn("logo-m7kni-com", html)
        self.assertNotIn("logo-m7kni-wordmark", html)

    def test_no_root_basis_override(self):
        """--m7-root-basis is a 0.8 correction for Material's 20px root. This
        site's root is 16px, which is what the tokens are authored against;
        applying the basis would shrink the whole type scale to 80%.

        Comments are stripped first: the stylesheet's own header names the
        token in order to say not to declare it."""
        body = re.sub(r"/\*.*?\*/", "", read("styles/trustheader.css"), flags=re.S)
        declarations = re.findall(r"--m7-root-basis\s*:[^;]*", body)
        self.assertEqual(declarations, [])

    def test_stylesheet_introduces_no_raw_colour(self):
        """No invented palette. Every colour comes from a token; #fff on the
        accent fill is the one literal the design sanctions, and it is not
        currently used because no accent-filled control survived."""
        css = read("styles/trustheader.css")
        body = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        found = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{3,8}\b", body)}
        self.assertLessEqual(found, {"#fff", "#ffffff"}, f"raw colours in trustheader.css: {found}")

    def test_the_hero_rule_keeps_its_four_colours_in_order(self):
        """The four-swatch device is the m7kni signature and the same four
        colours reappear as the feature-card top rules and on the OG card."""
        html = read("index.html")
        order = re.findall(r"th-rule__bar th-rule__bar--(\w+)", html)
        self.assertEqual(order[:4], ["accent", "product", "chart", "warn"])


class TestSecurityHeaders(unittest.TestCase):
    def test_pages_carry_no_executable_script(self):
        """Paired with `script-src 'none'` in _headers. Adding an executable
        script without also relaxing the CSP ships a page whose script never
        runs, and the only sign is a console error nobody is watching for.

        `type="application/ld+json"` is exempt and must stay exempt: HTML calls
        it a data block, so "prepare the script element" returns before the CSP
        check ever runs and the JSON-LD is parsed by consumers regardless.
        Relaxing script-src to "make the JSON-LD work" would be fixing a
        problem that does not exist."""
        for page in manifest():
            for tag in re.findall(r"<script\b[^>]*>", read(page["output"])):
                with self.subTest(page=page["url"], tag=tag):
                    self.assertIn('type="application/ld+json"', tag)

    def test_csp_is_present_and_closed(self):
        headers = read("_headers")
        self.assertIn("Content-Security-Policy:", headers)
        for directive in (
            "default-src 'none'",
            "frame-ancestors 'none'",
            "form-action 'none'",
            "base-uri 'none'",
        ):
            with self.subTest(directive=directive):
                self.assertIn(directive, headers)
        self.assertNotIn("unsafe-inline", headers)
        self.assertNotIn("unsafe-eval", headers)

    def test_headers_file_is_not_served_as_an_asset(self):
        """Cloudflare parses _headers out of the asset directory rather than
        serving it, so its presence in site/ is correct — this only pins that
        it is where the parser looks, at the asset root."""
        self.assertTrue((SITE / "_headers").is_file())


class TestGeneratedSurface(unittest.TestCase):
    def test_sitemap_and_llms_agree_with_the_manifest(self):
        sitemap = read("sitemap.xml")
        llms = read("llms.txt")
        for page in manifest():
            url = build.SITE_URL + page["url"]
            with self.subTest(page=page["url"]):
                if page.get("index", True):
                    self.assertIn(f"<loc>{url}</loc>", sitemap)
                    self.assertIn(f"]({url})", llms)
                else:
                    self.assertNotIn(f"<loc>{url}</loc>", sitemap)
                    self.assertNotIn(f"]({url})", llms)

    def test_llms_txt_keeps_the_two_claims_the_product_does_not_make(self):
        """A model summarising this file is the most likely thing to turn "in
        development" into "available", or a skipped check into a pass."""
        llms = read("llms.txt")
        self.assertIn("not generally available", llms)
        self.assertIn("never counted as a pass", llms)

    def test_the_og_png_ships_and_is_the_declared_size(self):
        """A mis-sized image is silently downgraded to a small card. The PNG is
        what ships — social unfurlers do not render SVG."""
        png = SITE / "assets" / "og-trustheader.png"
        self.assertTrue(png.is_file(), "run scripts/render-images.sh")
        # PNG IHDR: 8-byte signature, 4-byte length, 4-byte type, then w/h.
        raw = png.read_bytes()[16:24]
        width = int.from_bytes(raw[:4], "big")
        height = int.from_bytes(raw[4:], "big")
        self.assertEqual((width, height), (1200, 630))


if __name__ == "__main__":
    unittest.main()
