# Design decisions, stylesheets and brand assets

## Deviations from the artboards - decided, do not re-litigate

1. **No signup, trial, pricing or "request access" control.** The artboards draw none either; this
   is recorded because a well-meaning edit adds one. There is nothing shippable to request and no
   intake address to publish. The hero's "How it works" anchor is the only control on the site.
2. **No Documentation / Source / Contact links yet.** Adding one is the maintainer's decision. A `#` link left behind is a control that looks live and does nothing, and
   `tests/test_site_contract.py` fails on any `href="#"`.
3. **The parent is credited as live text, not the m7kni wordmark.** The artboards' footer says
   "Made by M7KNI Ltd." and draws no second mark. A contract test pins that no m7kni wordmark asset
   is referenced.

## Responsive layout

Keep the guarantee beside the assessment on desktop. Stack them in reading order when space
is tight. On narrow screens the summary flows across two columns, with Skipped on its own
neutral row. The finding label switches from column headings to "Findings". Keep a row index
above its section on narrow screens so it never steals space from the heading.

## The four stylesheets

Three are vendored or derived. Only `trustheader.css` is authored here.

- `static/styles/tokens.css` is a copy of <https://design.m7kni.io/tokens.css>, the only local edit being em dashes in comment
  prose rewritten as spaced hyphens. Re-copy the whole file. Never hand-edit a value and never
  hand-pick "the subset this page needs", which silently drifts. Check for drift against the
  published file:

  ```bash
  strip() { uv run --locked python -c "import re,sys;print(re.sub(r'/\*.*?\*/','',open(sys.argv[1]).read(),flags=re.S))" "$1"; }
  curl -sSfo /tmp/tokens.css https://design.m7kni.io/tokens.css
  diff <(strip /tmp/tokens.css) <(strip static/styles/tokens.css)
  ```
- `static/styles/fonts.css` is a copy of the font styles in the published `@m7kni/ui` package, with
  the three font paths rooted at `/fonts/`. Copy the Space Grotesk files and licence from there too.
- `static/styles/tokens-auto-dark.css` is **derived** from tokens.css: the `[data-theme="dark"]`
  block restated under `prefers-color-scheme`, because a media query cannot set an attribute and CSS
  has no way to re-apply another rule's declarations. Re-derive it, never retype it. A contract test
  compares the two declaration by declaration, so a token added upstream cannot end up dark in one
  file and light in the other.

**Link order is load-bearing** and pinned by a test: tokens, tokens-auto-dark, fonts, trustheader.

The token file only sets custom properties. Keep the reset, body styles and visible link and
focus treatments in the site stylesheet.

**`trustheader.css` states no colour at all** - no hex, no `oklch()`, no `rgb()`. A contract test
fails the build on one. A colour the page needs and the tokens do not have is a question for the
design system, not a local addition.

The favicon and social card are standalone SVGs. Use the published sRGB values for the
Deep teal background and the Signal mark. Set the browser theme colours to the navigation
colour for the corresponding scheme. The manifest uses the light navigation and canvas.

The OS preference selects the palette through CSS. The explicit light attribute overrides
a dark OS preference when capturing a light preview. No theme script is needed.

## Mark and verdicts

Use the paths and fills of the dark-surface TrustHeader mark in the design system.
The masthead, footer, error illustration, favicon and social card all sit on Deep teal.
Keep the lockup text live and hide the adjacent decorative SVG from assistive technology.

Pair each verdict with a different Phosphor duotone symbol. The neutral minus in a circle
keeps a skipped check distinct from a success or failure. Retain the Phosphor licence
alongside the assets when updating the icons.

## Social card

Use `just render-images` to rasterise both SVGs with Chrome. The social card needs the
same local Space Grotesk font as the page. The renderer loads the site stylesheet because
system font discovery can silently substitute another font for WOFF2.

## Screenshotting and measuring

**Headless Chrome clamps its window to 500px wide on macOS**, in both the old and the new headless
modes, so `--window-size=390,...` lays out at 500 and the screenshot is a 390px *crop* of a 500px
page. A page that looks like it overflows on mobile in a headless screenshot probably does not.
Measure inside a sized `<iframe>` and read `documentElement.scrollWidth` against `clientWidth` rather
than trusting the picture.

**Headless Chrome follows the machine's own colour preference and has no flag to override it**, so
shoot a theme by putting `data-theme="light"` or `"dark"` on `<html>` in a copy of the built page.
Both attributes are honoured - light because `tokens-auto-dark.css` excludes it, dark because
tokens.css declares it - so this exercises the real palettes and the escape hatch at once.