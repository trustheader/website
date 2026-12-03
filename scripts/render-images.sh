#!/usr/bin/env bash
#
# Rasterise the SVGs that have to ship as PNG:
#
#   static/assets/og-trustheader.svg -> og-trustheader.png    (1200x630)
#   static/assets/favicon.svg        -> apple-touch-icon.png  (180x180)
#   static/assets/favicon.svg        -> favicon-32.png        (32x32)
#
# favicon-32.png is the raster fallback for the SVG favicon. Every current
# browser takes the SVG, but feed readers, link unfurlers, some crawlers and
# older clients only look for a PNG or an ICO, and a site whose only icon is an
# SVG shows them nothing.
#
# Run after editing either SVG:  bash scripts/render-images.sh
#
# Why a browser and not rsvg-convert: the OG card is set in Hanken Grotesk and
# JetBrains Mono, which are vendored as .woff2 under static/fonts/ and are NOT
# installed on the machine. rsvg-convert resolves fonts through fontconfig,
# which does not read woff2, so it sees neither and silently falls back to
# Helvetica - a clean exit and a wrong card. Passing FONTCONFIG_FILE at a
# directory holding a .ttf build does not help either: on macOS rsvg ignores
# it, and both renders come out byte-identical.
#
# Inlining the SVG into an HTML document instead means the browser resolves its
# text against the same @font-face rules the site itself uses, so the card is
# set in exactly the faces the page is. The touch icon carries no text, but it
# goes through the same path rather than adding a second tool.
#
# --force-device-scale-factor=1 is what makes the output the declared size
# rather than a 2x render: twitter:card=summary_large_image wants the declared
# size, and a mis-sized image is silently downgraded to a small card.
set -euo pipefail

cd "$(dirname "$0")/.."

CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PORT=8123

[ -x "$CHROME" ] || { echo "Google Chrome not found at $CHROME"; exit 1; }

uv run --locked python build.py >/dev/null

uv run --locked python - <<'PY'
from pathlib import Path

# Each entry: source SVG, scratch page written into site/, output PNG, size.
CARDS = [
    ("static/assets/og-trustheader.svg", "_ogcard.html", 1200, 630),
    ("static/assets/favicon.svg", "_touchicon.html", 180, 180),
    ("static/assets/favicon.svg", "_favicon32.html", 32, 32),
]

for source, page, width, height in CARDS:
    svg = Path(source).read_text(encoding="utf-8")
    Path("site", page).write_text(
        '<!doctype html><html><head><meta charset="utf-8">'
        # fonts.css, not trustheader.css: the cards state their own colours as
        # sRGB literals (an SVG cannot read a custom property) and need only
        # the two @font-face declarations. It is the single vendored copy of
        # them, so the card is set in exactly the faces the page is.
        '<link rel="stylesheet" href="/styles/fonts.css">'
        "<style>html,body{margin:0;padding:0}"
        f"#card{{width:{width}px;height:{height}px;overflow:hidden}}"
        "#card svg{display:block;width:100%;height:100%}</style></head>"
        f'<body><div id="card">{svg}</div></body></html>',
        encoding="utf-8",
    )
PY

# Start the locked interpreter directly so $! is the server PID, not uv's.
SERVER_PYTHON="$(uv run --locked python -c 'import sys; print(sys.executable)')"
"$SERVER_PYTHON" -m http.server "$PORT" --directory site >/dev/null 2>&1 &
SERVER=$!
# shellcheck disable=SC2064
trap "kill $SERVER 2>/dev/null || true" EXIT
sleep 1

shoot() {
  local page="$1" out="$2" width="$3" height="$4"
  local profile chrome_pid waited
  profile="$(mktemp -d)"
  rm -f "$out"

  # Chrome's old headless mode does not always exit after --screenshot, so it
  # is capped rather than waited on. The PNG is written before it hangs.
  #
  # The cap is a hand-rolled watchdog, not `timeout`: coreutils is not
  # installed on either Mac, and neither `timeout` nor `gtimeout` exists. Under
  # `set -e` that is a hard "command not found" and the whole script dies with
  # a message about a missing PNG rather than a missing tool.
  "$CHROME" --headless --disable-gpu --hide-scrollbars \
    --force-device-scale-factor=1 --window-size="$width,$height" \
    --user-data-dir="$profile" \
    --screenshot="$PWD/$out" "http://localhost:$PORT/$page" >/dev/null 2>&1 &
  chrome_pid=$!
  waited=0
  while kill -0 "$chrome_pid" 2>/dev/null && [ "$waited" -lt 30 ]; do
    sleep 1
    waited=$((waited + 1))
  done
  kill "$chrome_pid" 2>/dev/null || true
  wait "$chrome_pid" 2>/dev/null || true
  rm -rf "$profile"

  test -f "$out" || { echo "no PNG was produced for $page"; exit 1; }
  local size
  size=$(sips -g pixelWidth -g pixelHeight "$out" | tr -d ' \n' |
    sed 's/.*pixelWidth:\([0-9]*\)pixelHeight:\([0-9]*\)/\1x\2/')
  [ "$size" = "${width}x${height}" ] ||
    { echo "wrong size for $out: $size (expected ${width}x${height})"; exit 1; }
  echo "rendered $out at $size"
}

shoot _ogcard.html static/assets/og-trustheader.png 1200 630
shoot _touchicon.html static/assets/apple-touch-icon.png 180 180
shoot _favicon32.html static/assets/favicon-32.png 32 32

# Rebuild so site/ carries the PNGs and not the scratch pages.
uv run --locked python build.py >/dev/null
