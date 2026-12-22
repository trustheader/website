# trustheader.app - TrustHeader marketing website

[![trustheader.app](https://img.shields.io/badge/site-trustheader.app-003f40?style=flat-square)](https://trustheader.app)
[![Deploy site](https://github.com/trustheader/website/actions/workflows/deploy.yml/badge.svg)](https://github.com/trustheader/website/actions/workflows/deploy.yml)
[![Licence: AGPL-3.0](https://img.shields.io/badge/licence-AGPL--3.0-003f40?style=flat-square)](LICENSE)
[![Cloudflare Workers](https://img.shields.io/badge/hosting-Cloudflare%20Workers-003f40?style=flat-square)](https://developers.cloudflare.com/workers/static-assets/)
[![Python 3.15](https://img.shields.io/badge/generator-Python%203.15%20stdlib-003f40?style=flat-square)](pyproject.toml)

The public marketing website for **TrustHeader** ([trustheader.app](https://trustheader.app)) - an
email-security reporting and posture platform for DMARC aggregate reports, DMARC failure reports
and SMTP TLS reports. TrustHeader archives the original payload, parses and normalises report
detail, enriches observed sending sources, runs 21 authentication and hygiene checks across DMARC,
SPF, DKIM, DNSSEC, MX hygiene, MTA-STS, TLS-RPT, DANE and BIMI, and exposes report data through an
authenticated API.

The product itself is built in
[`trustheader/trustheader`](https://github.com/trustheader/trustheader). It is under active development and not generally available, so this site has one job: say
accurately what the platform does, including its two core guarantees - reports are observations
from participating reporters, and a skipped check is never a pass. There is no signup, no trial
and no pricing.

![TrustHeader - Ingest, assess, report. A skipped check is never a pass. Covers DMARC, SPF, DKIM, DNSSEC, MTA-STS, TLS-RPT, DANE and BIMI.](static/assets/og-trustheader.png)

## Quick start

```bash
uv sync --locked                             # Python 3.15; pinned Ruff and ty
npm ci                                       # Wrangler

just build                                   # -> site/
just check                                   # Python checks, built-site tests and Wrangler dry-run

uv run --locked python -m http.server 8000 --directory site # preview the built site
just render-images                           # after editing og-trustheader.svg or favicon.svg
```

Read the Wrangler dry-run output, not just the exit code. The preview server does not apply
`_headers`, so it will not catch a CSP the real edge would enforce.

## How it is built

A stdlib-only Python generator (`build.py`) composes body fragments into a shared document shell
and derives the full discovery surface from a single manifest (`pages.toml`):

```mermaid
flowchart LR
    manifest["pages.toml"] --> build["build.py (Python stdlib)"]
    pages["pages/ (body fragments)"] --> build
    shared["shared/ (shell, JSON-LD)"] --> build
    static["static/ (Orbit CSS, fonts, assets)"] --> build
    build --> site["site/ (HTML, sitemap, robots, llms.txt, _headers)"]
    site --> worker["Cloudflare Worker (assets-only)"]
    worker --> domain["trustheader.app"]
```

```text
pages.toml   the manifest - canonical URL, indexability, which partials each page gets
pages/       body fragments (no <html>, <head> or <body>)
shared/      base.html, header, footer, JSON-LD partials
static/      copied verbatim into site/ - styles, self-hosted fonts, icons, the OG card
site/        generated output, gitignored, never edited by hand
```

There is no external static-site generator or Python runtime dependency. `build.py` emits the SEO
and agent-discovery surface directly: canonical URLs, Open Graph and Twitter cards, JSON-LD,
`sitemap.xml`, `robots.txt`, `llms.txt` and the `_headers` file, all derived from `pages.toml` so
they cannot disagree about what is published.

It deploys as an **assets-only Cloudflare Worker** - no `main`, no script, no bindings. Response
headers therefore come only from `_headers`; there is no Worker code to set them in.

Styling uses a local copy of **Orbit**, the m7kni design system. `tokens.css` and `fonts.css` are
copies of the design system's own files, `tokens-auto-dark.css` is the dark block restated under
`prefers-color-scheme` because this site has no theme toggle, and `trustheader.css` is the only
stylesheet authored here. It states no colour of its own: every value is a token, and a test fails
the build on a literal. Light is the default and dark follows the OS; both are AA.

## Deploying

Merging to `main` deploys. `.github/workflows/deploy.yml` runs the gate, then a second job builds the
site, mints the Cloudflare deploy credential for that run from the maintainer's credential broker and
deploys the Worker and its assets. The Cloudflare credential is not stored in this repository. Pull
requests run the gate without deploying and get no secret.

## Design and references

The "TrustHeader Marketing Site" artboards define the copy. Orbit defines the visual language.

- [AGENTS.md](AGENTS.md) - read before changing anything here; records the decisions, approved
  deviations, deliberate omissions and traps.
- [reference/design.md](reference/design.md) - source of the tokens, self-hosted font, icons,
  mark and layout constraints.
- [reference/discovery-surface.md](reference/discovery-surface.md) - conventions for
  `robots.txt`, `llms.txt`, `sitemap.xml`, JSON-LD, icons, OG cards and `security.txt`.

## Contributing, security and licence

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

The code and text are licensed under the
[GNU Affero General Public License, version 3](LICENSE).

**The TrustHeader name and logo are not licensed as trademarks.** The licence covers copyright in the
files. It gives no right to use the TrustHeader or M7KNI names, the TrustHeader mark or the social
card to brand another product or site, or to suggest endorsement. Replace them if you publish a
modified copy.

The font files under `static/fonts/` and the Phosphor icons keep their own licences, which sit
beside them.
