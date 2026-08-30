# trustheader.app

The marketing site for **TrustHeader** - an email-security reporting and posture platform for DMARC
aggregate reports, DMARC failure reports and SMTP TLS reports. It archives the original payload,
parses and normalises report detail, enriches observed sending sources, and exposes report data
through an authenticated API.

The product is built in `m7kni/dmarc-reporties`, which keeps that repository name on purpose. It is
under active development and not generally available, so this site has one job: say accurately what
the platform does. There is no signup, no trial and no pricing.

## How it is built

A ~250-line stdlib-only Python generator composes body fragments into a shared document shell:

```
pages.toml   the manifest - canonical URL, indexability, which partials each page gets
pages/       body fragments (no <html>, <head> or <body>)
shared/      base.html, header, footer, JSON-LD partials
static/      copied verbatim into site/ - styles, self-hosted fonts, icons, the OG card
site/        generated output, gitignored, never edited by hand
```

There is no static-site generator and no Python dependency to pin. `build.py` emits the SEO surface
directly: canonical URLs, Open Graph and Twitter cards, JSON-LD, `sitemap.xml`, `robots.txt`,
`llms.txt` and the `_headers` file, all derived from `pages.toml` so they cannot disagree about what
is published.

It deploys as an **assets-only Cloudflare Worker** - no `main`, no script, no bindings. Response
headers therefore come only from `_headers`; there is no Worker code to set them in.

Styling is **m7kni design system v2**, vendored rather than linked. `tokens.css` and `fonts.css` are
copies of the design system's own files, `tokens-auto-dark.css` is the dark block restated under
`prefers-color-scheme` because this site has no theme toggle, and `trustheader.css` is the only
stylesheet authored here. It states no colour of its own: every value is a token, and a test fails
the build on a literal. Light is the default and dark follows the OS; both are AA.

## Working on it

```bash
pip install .                                # metadata only; build.py needs nothing
npm ci                                       # wrangler

python build.py                              # -> site/
python -m unittest discover -s tests -v      # generator + assertions about the built HTML
npm run build                                # wrangler dry-run - read the output, not the exit code

python3 -m http.server 8000 --directory site # preview the built site
bash scripts/render-images.sh                # after editing og-trustheader.svg or favicon.svg
```

The preview server does not apply `_headers`, so it will not catch a CSP the real edge would enforce.

## Deploying

Push to `main`. `.github/workflows/deploy.yml` builds the site, runs the gate, reads the Cloudflare
deploy credential from OpenBao (no secret is stored in this repo), then deploys the Worker and its
assets. Pull requests run the gate without deploying.

The zone, the Worker, both custom domains, the `www` redirect and the OpenBao role are provisioned
and live. `AGENTS.md` records the identifiers.

## The design

The approved design is the "TrustHeader Marketing Site" Claude Design project: `TrustHeaderPage`
(desktop) and `TrustHeaderPageMobile`, both themes. It is the spec; its copy and structure are final.
It implements m7kni design system v2, whose own `FOUNDATIONS.md` is frozen and answers most questions
about why this site looks the way it does.

Before reading or changing anything here, read **`AGENTS.md`** - it records the decisions, the
approved deviations from the design, the deliberate omissions, and the traps.
