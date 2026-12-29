"""Assertions about the BUILT site.

Everything here pins something a well-meaning edit breaks silently: a design
decision that has a reason, a policy that is only visible in one file, or a
pairing between two files that has to stay in step.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import build

SITE = ROOT / "site"


def setUpModule():
    build.build(ROOT)


def read(relative: str) -> str:
    return (SITE / relative).read_text(encoding="utf-8")


def manifest() -> list[dict]:
    return tomllib.loads((ROOT / "pages.toml").read_text(encoding="utf-8"))["page"]


class TestEveryPage(unittest.TestCase):
    def test_sitemap_dates_every_indexable_url(self):
        sitemap = read("sitemap.xml")
        self.assertEqual(sitemap.count("<url>"), sitemap.count("<lastmod>"))
        lastmods = re.findall(r"<lastmod>([^<]+)</lastmod>", sitemap)
        self.assertTrue(all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) for value in lastmods))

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


def _workflow_job_steps(workflow: str, job_name: str) -> list[dict[str, object]]:
    """Extract parsed steps (uses, with, run) for a named job in a GitHub Actions workflow."""
    lines = workflow.splitlines()
    in_jobs = False
    in_job = False
    in_steps = False
    steps: list[dict[str, object]] = []
    current: dict[str, object] | None = None
    in_with = False
    in_run_block = False

    def strip_comment(value: str) -> str:
        return re.sub(r"\s+#.*$", "", value).strip()

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent == 0:
            in_jobs = stripped == "jobs:"
            in_job = False
            in_steps = False
            continue
        if not in_jobs:
            continue
        if indent == 2 and stripped.endswith(":"):
            in_job = stripped[:-1] == job_name
            in_steps = False
            current = None
            in_with = False
            in_run_block = False
            continue
        if not in_job:
            continue
        if indent == 4:
            in_steps = stripped == "steps:"
            current = None
            in_with = False
            in_run_block = False
            continue
        if not in_steps:
            continue
        if indent == 6 and stripped.startswith("- "):
            current = {"uses": "", "with": {}, "run": ""}
            steps.append(current)
            in_with = False
            in_run_block = False
            entry = stripped[2:].strip()
            key, _, val = entry.partition(":")
            if key == "uses":
                current["uses"] = strip_comment(val)
            elif key == "run":
                val = val.strip()
                if val in ("|", ">", "|-", ">-"):
                    in_run_block = True
                else:
                    current["run"] = val
            continue
        if current is None:
            continue
        if in_run_block:
            if indent >= 10:
                existing = str(current["run"])
                current["run"] = f"{existing}\n{stripped}" if existing else stripped
                continue
            in_run_block = False
        if indent == 8:
            in_with = False
            key, _, val = stripped.partition(":")
            if key == "uses":
                current["uses"] = strip_comment(val)
            elif key == "with":
                in_with = True
            elif key == "run":
                val = val.strip()
                if val in ("|", ">", "|-", ">-"):
                    in_run_block = True
                else:
                    current["run"] = val
        elif in_with and indent == 10:
            key, _, val = stripped.partition(":")
            with_map = current["with"]
            assert isinstance(with_map, dict)
            with_map[key.strip()] = strip_comment(val).strip("'\"")
    return steps


def _justfile_recipe(justfile: str, name: str) -> list[str]:
    lines = justfile.splitlines()
    body: list[str] = []
    in_recipe = False
    for line in lines:
        if not in_recipe:
            if line == f"{name}:" or line.startswith(f"{name}: "):
                in_recipe = True
            continue
        if not line.strip():
            if body:
                break
            continue
        if line.startswith((" ", "\t")):
            body.append(line.strip())
        else:
            break
    return body


class TestDeployCheckout(unittest.TestCase):
    def test_every_checkout_has_the_history_the_sitemap_dates_need(self):
        """A depth-one checkout dates every page with the latest commit."""
        workflow = (ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
        checkouts = workflow.count("uses: actions/checkout@")
        self.assertGreater(checkouts, 0)
        self.assertEqual(workflow.count("fetch-depth: 0"), checkouts)


class TestDeployRuntime(unittest.TestCase):
    def test_deploy_job_uses_setup_python_without_uv(self):
        """build.py is stdlib-only, so the deploy job uses setup-python directly without uv."""
        workflow = (ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
        deploy_steps = _workflow_job_steps(workflow, "deploy")
        self.assertTrue(deploy_steps, "deploy job must have steps")

        uses_values = [str(step["uses"]) for step in deploy_steps if step["uses"]]
        self.assertFalse(
            any("setup-uv" in uses for uses in uses_values),
            f"deploy job must not use setup-uv: {uses_values}",
        )

        setup_python_steps = [
            step for step in deploy_steps if str(step["uses"]).startswith("actions/setup-python@")
        ]
        self.assertEqual(
            len(setup_python_steps),
            1,
            f"deploy job must configure actions/setup-python once: {uses_values}",
        )
        python_uses = str(setup_python_steps[0]["uses"])
        self.assertRegex(
            python_uses,
            r"^actions/setup-python@[0-9a-f]{40}$",
            f"actions/setup-python must be SHA-pinned: {python_uses}",
        )
        python_with = setup_python_steps[0]["with"]
        assert isinstance(python_with, dict)
        self.assertEqual(python_with.get("python-version-file"), ".python-version")
        self.assertFalse(
            python_with.get("cache"),
            f"deploy job setup-python must not enable a package cache: {python_with}",
        )
        self.assertFalse(
            python_with.get("cache-dependency-path"),
            f"deploy job setup-python must not set cache-dependency-path: {python_with}",
        )

        runs = [str(step["run"]) for step in deploy_steps if step["run"]]
        for cmd in runs:
            self.assertNotRegex(cmd, r"\buv\b", f"deploy job must not invoke uv: {cmd!r}")
            self.assertNotRegex(
                cmd,
                r"\bjust\s+build(?:\s|$)",
                f"deploy job must use the plain python3 build recipe: {cmd!r}",
            )
        self.assertIn("just build-deploy", runs)

        recipe = _justfile_recipe((ROOT / "justfile").read_text(encoding="utf-8"), "build-deploy")
        self.assertTrue(recipe, "justfile must define a build-deploy recipe")
        self.assertIn("python3 build.py", recipe)
        for line in recipe:
            self.assertNotRegex(
                line, r"\buv\b", f"build-deploy recipe must not invoke uv: {line!r}"
            )

        check_steps = _workflow_job_steps(workflow, "check")
        self.assertTrue(
            any("setup-uv" in str(step["uses"]) for step in check_steps),
            "check job must keep setup-uv for locked dev tooling",
        )
        self.assertTrue(
            any("uv sync --locked" in str(step["run"]) for step in check_steps),
            "check job must keep uv sync --locked",
        )

    def test_build_script_runs_with_plain_python_stdlib(self):
        """build.py must execute cleanly with stdlib-only Python and no virtualenv."""
        env = {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"}
        result = subprocess.run(
            [sys.executable, "-I", "-S", str(ROOT / "build.py")],
            cwd=ROOT,
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertIn("built ", result.stdout)
        self.assertTrue((SITE / "index.html").is_file())
        self.assertGreater((SITE / "index.html").stat().st_size, 0)


class TestNoDeadLinks(unittest.TestCase):
    def test_every_page_links_the_source_and_the_docs(self):
        for page in manifest():
            with self.subTest(page=page["url"]):
                html = read(page["output"])
                self.assertIn('href="https://github.com/trustheader/trustheader"', html)
                self.assertIn('href="https://docs.trustheader.app/"', html)

    def test_no_placeholder_hrefs(self):
        """The design was drawn with href="#" on the buttons and the footer
        links. Those surfaces are removed, not stubbed - a `#` link left behind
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


class TestConsent(unittest.TestCase):
    """Analytics is opt-in, so every page needs the bar, a way back to the
    choice, and the policy that both point at."""

    def test_every_page_can_give_and_withdraw_consent(self):
        for page in manifest():
            html = markup(page["output"])
            with self.subTest(page=page["url"]):
                self.assertIn('src="/js/consent-bar.js"', html)
                self.assertIn('href="/styles/consent-bar.css"', html)
                self.assertIn("data-consent-open", html)
                self.assertIn('href="/privacy/"', html)
        self.assertIn('href="/privacy/"', read("js/consent-bar.js"))
        self.assertIn("runs only if you agree", read("privacy/index.html"))


class TestStaticJavaScript(unittest.TestCase):
    def test_syntax_check_rejects_invalid_classic_scripts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "package.json").write_text('{"type": "module"}', encoding="utf-8")
            script = root / "static/js/syntax-probe.js"
            script.parent.mkdir(parents=True)
            for source in ("const broken = ;", "export {};"):
                with self.subTest(source=source):
                    script.write_text(source, encoding="utf-8")
                    result = subprocess.run(
                        [
                            "just",
                            "--justfile",
                            str(ROOT / "justfile"),
                            "--working-directory",
                            directory,
                            "check-js",
                        ],
                        cwd=root,
                        stdin=subprocess.DEVNULL,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("SyntaxError:", result.stderr)
                    self.assertIn("syntax-probe.js:1", result.stderr)


def uncommented(relative: str) -> str:
    """A stylesheet with its comment prose stripped.

    Several rules below are stated as prohibitions, and every one of these
    files explains its prohibition in a comment that names the banned thing.
    Matching against the raw text would fail on the explanation."""
    return re.sub(r"/\*.*?\*/", "", read(relative), flags=re.DOTALL)


def markup(relative: str) -> str:
    """A built page with its HTML comments stripped.

    Same reason. The masthead comment cites the design system URL the mark was
    copied from, which is a citation and not a fetch; a raw-text search for
    that host would read it as one."""
    return re.sub(r"<!--.*?-->", "", read(relative), flags=re.DOTALL)


class TestDesignSystemRules(unittest.TestCase):
    """This site is a consumer of the m7kni Orbit design system, not its own
    design. https://design.m7kni.io/docs/adoption.md, "Consuming": a static
    marketing page takes tokens plus CSS and never restates a colour value."""

    # The two pages the design covers, and the templates that compose them.
    DESIGNED = (
        "pages/index.html",
        "pages/404.html",
        "pages/privacy.html",
        "shared/base.html",
        "shared/header.html",
        "shared/footer.html",
    )

    def test_the_stylesheet_states_no_colour_of_its_own(self):
        """A colour stated here is one the design system does not know about,
        so it drifts from every other m7kni surface the moment either side
        moves. The tokens are where a new colour goes; if the system has not
        got it, that is a question for the system."""
        body = uncommented("styles/trustheader.css")
        self.assertEqual(
            re.findall(r"#[0-9a-fA-F]{3,8}\b", body),
            [],
            "trustheader.css states a raw colour; put it in the design system instead",
        )
        # A computed colour is the same defect wearing a different hat.
        # color-mix() is exempt: it derives from a token rather than replacing
        # one, and FOUNDATIONS.md requires it for in-surface furniture.
        for function in ("oklch(", "rgb(", "rgba(", "hsl(", "hsla("):
            self.assertNotIn(function, body, f"trustheader.css computes a colour with {function}")

    def test_no_filter_is_applied_to_anything(self):
        """A CSS filter on a brand mark is the failure this pins. Inverting an
        m7kni wordmark turns its jade dot pink, and the TrustHeader mark is
        two colours, so a filter would take it off the token palette entirely.
        Nothing in this design needs one: there is no translucent chrome, so
        not even backdrop-filter is sanctioned any more."""
        body = uncommented("styles/trustheader.css")
        offenders = [
            line.strip() for line in body.splitlines() if re.search(r"[-\w]*filter\s*:", line)
        ]
        self.assertEqual(offenders, [], "a filter declaration appeared in trustheader.css")

    def test_no_m7kni_wordmark_is_advertised(self):
        """m7kni is under a standing no-cross-advertising rule. The design
        draws the parent as a mono line of live text, so no wordmark asset is
        referenced at all, and the .io and .com wordmarks must never be."""
        for page in manifest():
            html = read(page["output"])
            with self.subTest(page=page["url"]):
                self.assertIn("Made by M7KNI Ltd.", html)
                for asset in ("logo-m7kni-plain", "logo-m7kni-com", "logo-m7kni-wordmark"):
                    self.assertNotIn(asset, html, f"{asset} is referenced")

    def test_the_brand_mark_is_the_official_one_everywhere_it_appears(self):
        """Signal on Deep teal uses the same two paths and fills at every size."""
        official = (
            '<g fill="#8cebd2"><path d="M5 29 27 46q4 3 8 0l22-17q6 1 9 0v23q0 11-11 11H16Q5 63 5 52ZM8 24q3-5 10-5h24q1 3 4 6l-15 12Z"/></g>'
            '<g fill="#ffbf47" color="#ffbf47"><path fill-rule="evenodd" d="M69 14a12 12 0 1 1-24 0 12 12 0 1 1 24 0Zm-7 0a5 5 0 1 0-10 0 5 5 0 1 0 10 0Z"/></g>'
        )
        for page in manifest():
            with self.subTest(page=page["url"]):
                html = markup(page["output"])
                # The error page also uses the mark as its illustration.
                error_page = page["output"] == "404.html"
                self.assertEqual(html.count(official), 3 if error_page else 2)
                if error_page:
                    illustration = html.split('class="th-signal"', 1)[1].split("</div>", 1)[0]
                    self.assertIn(official, illustration)
                for area in ("header", "footer"):
                    section = html.split(f"<{area} ", 1)[1].split(f"</{area}>", 1)[0]
                    self.assertIn(official, section)
                    self.assertIn('class="th-lockup__name">TrustHeader</span>', section)
        for asset in ("favicon.svg", "og-trustheader.svg"):
            with self.subTest(asset=asset):
                source = read(f"assets/{asset}")
                self.assertEqual(source.count(official), 1)
                self.assertIn('fill="#003f40"', source)
        self.assertIn("Space Grotesk", read("assets/og-trustheader.svg"))
        self.assertTrue((SITE / "assets/Phosphor-LICENCE.txt").is_file())

    def test_verdicts_are_shape_and_word_rather_than_colour_alone(self):
        """A reader who cannot separate the colours still has a symbol and a verdict."""
        html = markup("index.html")
        verdicts = re.findall(
            r'<span class="th-find__verdict th-find__verdict--([a-z]+)" role="cell">'
            r'<svg data-icon="([A-Za-z]+)"[^>]*aria-hidden="true"[^>]*>'
            r"(<path .*?)</svg><span>([A-Z]+)</span></span>",
            html,
        )
        expected = [
            ("ok", "CheckCircle", "PASS"),
            ("ok", "CheckCircle", "PASS"),
            ("warn", "Warning", "WARN"),
            ("fail", "WarningOctagon", "FAIL"),
            ("skipped", "MinusCircle", "SKIPPED"),
        ]
        self.assertEqual([(tone, icon, text) for tone, icon, _, text in verdicts], expected)
        self.assertEqual(len({shape for _, _, shape, _ in verdicts}), 4)
        for _, _, shape, _ in verdicts:
            self.assertIn('opacity="0.34"', shape)

    def test_a_skipped_check_is_treated_as_neither_pass_nor_fail(self):
        """The product's central claim, drawn rather than asserted: the skipped
        row and the skipped stat are dimmed and set back onto the canvas, and
        the panel spells out why. Losing the treatment turns the page's own
        argument into a colour choice nobody has to keep."""
        html = read("index.html")
        self.assertIn("th-find--skipped", html)
        self.assertIn("th-stat--skipped", html)
        self.assertIn("which is not the same as passing", html)
        self.assertIn("A skipped check is never a pass.", html)

    def test_the_pages_carry_no_inline_style_attribute(self):
        """The Claude Design export inlines every declaration. Shipping that
        leaves the design unmaintainable and, more to the point, unthemeable:
        an inline value cannot respond to prefers-color-scheme."""
        for page in manifest():
            with self.subTest(page=page["url"]):
                self.assertEqual(
                    re.findall(r'<[^>]+\sstyle="[^"]*"', read(page["output"])),
                    [],
                    f"{page['url']} has an inline style attribute",
                )

    def test_the_pages_use_only_a_spaced_hyphen(self):
        """No em dash, no en dash, anywhere this site publishes. Checked in the
        sources AND in the built pages, because the manifest supplies the
        <title> and a dash there never appears in any page fragment."""
        for dash in ("—", "–"):
            for source in self.DESIGNED + ("pages.toml",):
                with self.subTest(dash=dash, source=source):
                    self.assertNotIn(dash, (ROOT / source).read_text(encoding="utf-8"))
            for page in manifest():
                with self.subTest(dash=dash, page=page["url"]):
                    self.assertNotIn(dash, read(page["output"]))

    def test_the_type_is_self_hosted_and_the_v1_face_is_gone(self):
        """No visitor is handed to a third party to render the page. The design
        system permits a static site to link design.m7kni.io/fonts.css
        directly; this site does not, and the CSP's `font-src 'self'` would
        block it anyway. Geist was the v1 face: a leftover copy is a font
        nothing references, shipped on every deploy."""
        for page in manifest():
            html = markup(page["output"])
            for host in ("fonts.googleapis.com", "fonts.gstatic.com", "design.m7kni.io"):
                with self.subTest(page=page["url"], host=host):
                    self.assertNotIn(host, html, f"{page['url']} fetches type from {host}")
        faces = {f"space-grotesk-{subset}.woff2" for subset in ("latin", "latin-ext", "vietnamese")}
        css = read("styles/fonts.css")
        font_dir = SITE / "fonts"
        licence = font_dir / "space-grotesk-LICENCE.txt"
        self.assertEqual({font.name for font in font_dir.iterdir()}, faces | {licence.name})
        self.assertEqual(set(re.findall(r"url\(/fonts/([^)]+)\)", css)), faces)
        self.assertEqual(css.count('font-family: "Space Grotesk";'), len(faces))
        self.assertTrue(licence.is_file())
        for page in manifest():
            self.assertIn(
                'rel="preload" href="/fonts/space-grotesk-latin.woff2"', markup(page["output"])
            )
        for face in faces:
            self.assertTrue((font_dir / face).read_bytes().startswith(b"wOF2"))


class TestTheme(unittest.TestCase):
    """Light is the default and dark is first-class, both AA, both from the
    tokens alone. FOUNDATIONS.md fixes that; this pins how it is wired."""

    def test_the_tokens_are_vendored_with_both_themes(self):
        tokens = read("styles/tokens.css")
        self.assertIn(":root {", tokens)
        self.assertIn('[data-theme="dark"] {', tokens)
        self.assertIn("--color-bg-accent:", tokens)

    def test_the_theme_colours_follow_the_navigation_and_canvas(self):
        tokens = read("styles/tokens.css")
        self.assertIn("--color-bg-action: #ffbf47;", tokens)
        self.assertIn("--color-bg-canvas: #ffffff;", tokens)
        self.assertIn("--color-bg-canvas: #07191c;", tokens)
        colours = re.findall(r"--color-bg-nav: (#[a-f0-9]+);", tokens)
        self.assertEqual(colours, ["#003f40", "#002e32"])
        for page in manifest():
            self.assertEqual(
                re.findall(r'<meta name="theme-color" content="([^"]+)"', markup(page["output"])),
                colours,
            )
        app = json.loads(read("site.webmanifest"))
        self.assertEqual(app["theme_color"], colours[0])
        self.assertEqual(app["background_color"], "#ffffff")

    def test_dark_is_reachable_without_restating_a_single_token(self):
        """tokens.css keys dark off [data-theme="dark"] for apps that ship a
        toggle. This site has none, so tokens-auto-dark.css restates that block
        under prefers-color-scheme - and it has to be a copy, because a media
        query cannot set an attribute and CSS cannot re-apply another rule's
        declarations.

        Compared declaration by declaration rather than by eye: a token added
        upstream that the copy misses is dark in one place and light in the
        other, and nothing else would notice."""
        block = re.search(
            r'\[data-theme="dark"\]\s*\{(.*?)\n\}', read("styles/tokens.css"), re.DOTALL
        )
        assert block is not None, "tokens.css has no dark block"
        mirrored = re.search(
            r"@media \(prefers-color-scheme: dark\) \{\s*"
            r':root:not\(\[data-theme="light"\]\)\s*\{(.*?)\n  \}',
            read("styles/tokens-auto-dark.css"),
            re.DOTALL,
        )
        assert mirrored is not None, "tokens-auto-dark.css has no mirrored block"

        def declarations(text: str) -> dict[str, str]:
            return dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", text))

        self.assertEqual(declarations(mirrored.group(1)), declarations(block.group(1)))
        self.assertGreater(len(declarations(block.group(1))), 0)

    def test_footer_cookie_button_uses_the_dark_surface_focus_colour(self):
        rules = re.findall(r"([^{}]+)\{([^{}]*)\}", uncommented("styles/trustheader.css"))
        self.assertTrue(
            any(
                ".th-footer__meta button:focus-visible"
                in {" ".join(selector.split()) for selector in selectors.split(",")}
                and re.search(
                    r"(?:^|;)\s*outline-color:\s*var\(--color-bg-nav-selected\)\s*(?:;|$)", body
                )
                for selectors, body in rules
            ),
            "The footer cookie button needs the navigation focus colour on Deep teal",
        )

    def test_the_stylesheets_load_in_the_order_they_depend_on(self):
        """tokens.css declares the light palette on :root, tokens-auto-dark.css
        re-points it and must come after, and trustheader.css maps onto both
        and must come last. Any other order silently drops a layer."""
        for page in manifest():
            order = re.findall(
                r'<link rel="stylesheet" href="/styles/([^"]+)">', read(page["output"])
            )
            with self.subTest(page=page["url"]):
                self.assertEqual(
                    order,
                    [
                        "tokens.css",
                        "tokens-auto-dark.css",
                        "fonts.css",
                        "consent-bar.css",
                        "trustheader.css",
                    ],
                )

    def test_the_page_declares_both_schemes(self):
        """`light` alone was honest while the design was drawn light only. With
        dark wired, it would tell the browser to keep form controls and
        scrollbars light against a dark page."""
        for page in manifest():
            with self.subTest(page=page["url"]):
                self.assertIn(
                    '<meta name="color-scheme" content="light dark">', read(page["output"])
                )

    def test_motion_stays_inside_the_systems_band_and_collapses_on_request(self):
        """FOUNDATIONS.md: 120-200ms, ease-out, no bounce. The duration tokens
        are the only durations, and smooth scrolling is neither a transition
        nor an animation, so a blanket duration override misses it."""
        body = uncommented("styles/trustheader.css")
        durations = set(re.findall(r"transition:[^;]*?(--duration-[\w-]+)", body))
        self.assertIn("var(--ease-glide)", body)
        self.assertTrue(durations, "no transition uses a duration token")
        self.assertLessEqual(durations, {"--duration-fast", "--duration-base", "--duration-slow"})
        # 0ms is the reduced-motion collapse, which is the required behaviour
        # rather than a duration choice. Any other literal is a value the
        # system did not pick, and drifts out of the 120-200ms band unnoticed.
        self.assertEqual(
            [d for d in re.findall(r"\b\d+m?s\b", body) if d != "0ms"],
            [],
            "a hand-written duration",
        )
        self.assertIn("prefers-reduced-motion: reduce", body)
        self.assertIn("scroll-behavior: auto", body)


class TestDiscoverySurface(unittest.TestCase):
    """The SEO and agent-discovery surface shared with the other M7KNI sites.

    These are the parts that must not silently diverge.
    """

    def test_the_icon_set_has_a_raster_fallback(self):
        """Every current browser takes the SVG, but feed readers, unfurlers and
        some crawlers only look for a PNG."""
        html = read("index.html")
        self.assertIn('<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">', html)
        self.assertIn('href="/assets/favicon-32.png" sizes="32x32" type="image/png"', html)
        for asset in ("favicon.svg", "favicon-32.png", "apple-touch-icon.png"):
            with self.subTest(asset=asset):
                self.assertTrue((SITE / "assets" / asset).is_file())

    def test_publishers_reference_one_organization_entity(self):
        """A repeated inline publisher stub is two anonymous nodes that no
        consumer can join up. One @id-addressed Organization, referenced by
        both, is one entity - and it is the same node m7kni.com publishes."""
        blocks = [
            json.loads(b)
            for b in re.findall(
                r'<script type="application/ld\+json">\s*(.*?)\s*</script>',
                read("index.html"),
                re.DOTALL,
            )
        ]
        # Counted, not dict-collapsed: two Organization nodes would overwrite
        # each other in a {type: node} mapping and the duplicate - which is
        # exactly the "two anonymous entities" failure this pins - would pass.
        orgs = [b for b in blocks if b["@type"] == "Organization"]
        self.assertEqual(len(orgs), 1, "there must be exactly one Organization node")
        org_id = orgs[0]["@id"]
        self.assertEqual(org_id, "https://m7kni.com/#organization")

        for name in ("WebSite", "SoftwareApplication"):
            nodes = [b for b in blocks if b["@type"] == name]
            with self.subTest(node=name):
                self.assertEqual(len(nodes), 1)
                self.assertEqual(nodes[0]["publisher"], {"@id": org_id})

    def test_every_named_ai_crawler_has_its_own_complete_group(self):
        """The list is shared with the other M7KNI sites. A crawler with its own
        group reads ONLY that group, so dropping one silently removes its
        Content-Signal too."""
        groups: list[tuple[str, list[str]]] = []
        for line in read("robots.txt").splitlines():
            line = line.strip()
            if line.startswith("User-agent:"):
                groups.append((line.split(":", 1)[1].strip(), []))
            elif line and groups and not line.startswith("#"):
                groups[-1][1].append(line)

        agents = [name for name, _ in groups]
        self.assertEqual(agents[0], "*")
        self.assertEqual(sorted(agents[1:]), sorted(build.AI_CRAWLERS))

        # Per GROUP, not in total: a crawler with its own group never sees the
        # wildcard's directives, so a group missing its own copy is silently
        # ungoverned even while the file-wide count still looks right.
        for name, directives in groups:
            with self.subTest(agent=name):
                self.assertIn("Allow: /", directives)
                self.assertEqual(directives.count(build.CONTENT_SIGNAL), 1)


class TestSecurityHeaders(unittest.TestCase):
    def test_pages_carry_only_the_three_known_script_shapes(self):
        """The CSP carries 'unsafe-inline', so it no longer stops a stray
        script from running - this test is what stops one instead. Every
        <script> on a page must be one of exactly two known shapes, and a
        third is a deliberate decision rather than something that slips in.

        `type="application/ld+json"` is a data block: "prepare the script
        element" returns before the CSP check ever runs, so it was never
        governed by script-src in the first place. The others are the
        analytics loader the CSP exists to admit, Zaraz, and the cookie bar
        that controls it, both same-origin. Each is an
        external src, never inline: an
        inline script here would now execute, which is exactly the regression
        worth catching."""
        allowed = (
            'type="application/ld+json"',
            'src="/cdn-cgi/zaraz/i.js"',
            'src="/js/consent-bar.js"',
        )
        for page in manifest():
            # Comments first: markup inside one never executes, and the head
            # comments here discuss <script> by name, which the bare pattern
            # would otherwise report as a stray tag.
            body = re.sub(r"<!--.*?-->", "", read(page["output"]), flags=re.DOTALL)
            for tag in re.findall(r"<script\b[^>]*>", body):
                with self.subTest(page=page["url"], tag=tag):
                    self.assertTrue(
                        any(shape in tag for shape in allowed),
                        f"unexpected script tag: {tag}",
                    )

    def test_every_script_source_is_same_origin(self):
        """No page may load a script from another host, a removed analytics
        collector included. A protocol-relative URL is another host too."""
        for page in manifest():
            sources = re.findall(
                r"""<script\b[^>]*\bsrc\s*=\s*["']?([^"'\s>]+)""",
                read(page["output"]),
                re.IGNORECASE,
            )
            with self.subTest(page=page["url"]):
                self.assertTrue(sources, "the analytics loader is missing")
                for source in sources:
                    self.assertRegex(source, r"^/(?!/)")
                self.assertNotIn("data-site=", read(page["output"]))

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
        # Match each directive whole, up to its delimiter, rather than as a
        # substring: `assertIn("script-src 'self'")` also passes for
        # `script-src 'self' https://anything-else`, which is the widening
        # this test exists to catch.
        #
        # 'unsafe-inline' is here on purpose and its reason is in
        # build.headers(): Zaraz appends a <script> it fills with innerHTML,
        # and a static-assets site has no nonce to give it. Because that
        # keyword is present, script-src no longer blocks a stray inline
        # script - test_pages_carry_only_the_two_known_script_shapes is what
        # guards that now. 'unsafe-eval' was never needed and must stay out.
        self.assertIn(
            "script-src 'self' 'unsafe-inline';",
            headers,
        )
        # script-src-attr is what keeps 'unsafe-inline' from also re-permitting
        # onclick= and friends: a bare script-src governs inline elements and
        # inline handler attributes alike.
        self.assertIn("script-src-attr 'none';", headers)
        self.assertIn("connect-src 'self'\n", headers)
        self.assertNotIn("unsafe-eval", headers)
        self.assertNotIn("unsafe-hashes", headers)
        self.assertNotIn("*", headers.split("Content-Security-Policy:")[1].split("\n")[0])

    def test_headers_file_is_not_served_as_an_asset(self):
        """Cloudflare parses _headers out of the asset directory rather than
        serving it, so its presence in site/ is correct - this only pins that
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
        """A model summarising this file is the most likely thing to turn
        self-hosted into a hosted service, or a skipped check into a pass."""
        llms = read("llms.txt")
        self.assertIn("There is no hosted service", llms)
        self.assertIn("never counted as a pass", llms)

    def test_the_og_png_ships_and_is_the_declared_size(self):
        """A mis-sized image is silently downgraded to a small card. The PNG is
        what ships - social unfurlers do not render SVG."""
        png = SITE / "assets" / "og-trustheader.png"
        self.assertTrue(png.is_file(), "run scripts/render-images.sh")
        # PNG IHDR: 8-byte signature, 4-byte length, 4-byte type, then w/h.
        raw = png.read_bytes()[16:24]
        width = int.from_bytes(raw[:4], "big")
        height = int.from_bytes(raw[4:], "big")
        self.assertEqual((width, height), (1200, 630))


if __name__ == "__main__":
    unittest.main()
