"""The generator's own logic, tested without touching the filesystem."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import build  # noqa: E402


class TestRender(unittest.TestCase):
    def test_fills_every_slot(self):
        self.assertEqual(
            build.render("a {{ one }} b {{ two }}", {"one": "1", "two": "2"}),
            "a 1 b 2",
        )

    def test_unknown_slot_raises(self):
        """A missing value must be loud. The alternative is a page that ships
        with a literal `{{ canonical }}` in its <head>, which nothing notices."""
        with self.assertRaises(KeyError):
            build.render("{{ nope }}", {})

    def test_substitution_is_not_rescanned(self):
        """Page copy containing a slot-shaped string must not be able to inject
        one. Single-pass substitution is what guarantees that."""
        out = build.render("{{ body }}", {"body": "{{ title }}", "title": "SECRET"})
        self.assertEqual(out, "{{ title }}")

    def test_loose_braces_are_left_alone(self):
        """The pattern requires exactly one space inside the braces, so CSS and
        JS that happens to double a brace is not a slot."""
        self.assertEqual(build.render("a{{b}}c", {}), "a{{b}}c")
        self.assertEqual(build.render("{{  spaced  }}", {}), "{{  spaced  }}")


class TestManifestDerivedFiles(unittest.TestCase):
    PAGES = [
        {"url": "/", "title": "Home", "description": "The home page.", "index": True},
        {"url": "/hidden/", "title": "Hidden", "description": "Not for search.", "index": False},
    ]

    def test_sitemap_excludes_unindexed_pages(self):
        xml = build.sitemap(self.PAGES, "https://example.test")
        self.assertIn("https://example.test/", xml)
        self.assertNotIn("/hidden/", xml)

    def test_llms_txt_excludes_unindexed_pages(self):
        txt = build.llms_txt(self.PAGES, "https://example.test")
        self.assertIn("[Home](https://example.test/)", txt)
        self.assertNotIn("Hidden", txt)

    def test_robots_gives_every_named_crawler_its_own_full_group(self):
        """Per RFC 9309 a crawler with its own group reads ONLY that group, so
        the wildcard's Allow and Content-Signal never reach it. Every directive
        has to be repeated rather than inherited."""
        txt = build.robots("https://example.test")
        for agent in build.AI_CRAWLERS:
            group = f"User-agent: {agent}\nAllow: /\n{build.CONTENT_SIGNAL}"
            self.assertIn(group, txt, f"{agent} is missing a directive")
        self.assertIn("Sitemap: https://example.test/sitemap.xml", txt)

    def test_headers_comments_stay_flush_left(self):
        """An indented line inside a _headers rule block is parsed as a header,
        so a comment that drifts right silently becomes one."""
        for line in build.headers().splitlines():
            if line.lstrip().startswith("#"):
                self.assertFalse(line.startswith(" "), f"indented comment: {line!r}")


if __name__ == "__main__":
    unittest.main()
