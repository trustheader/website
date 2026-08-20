# trustheader.app

The marketing site for **TrustHeader** — an email-security reporting and posture platform for DMARC
aggregate reports, DMARC failure reports and SMTP TLS reports. It archives the original payload,
parses and normalises report detail, enriches observed sending sources, and exposes report data
through an authenticated API.

The product is built in `m7kni/dmarc-reporties`, which keeps that repository name on purpose. It is
under active development and not generally available, so this site has one job: say accurately what
the platform does. There is no signup, no trial and no pricing.

## How it is built

A ~250-line stdlib-only Python generator composes body fragments into a shared document shell:

```
pages.toml   the manifest — canonical URL, indexability, which partials each page gets
pages/       body fragments (no <html>, <head> or <body>)
shared/      base.html, header, footer, JSON-LD partials
static/      copied verbatim into site/ — styles, self-hosted fonts, icons, the OG card
site/        generated output, gitignored, never edited by hand
```

There is no static-site generator and no Python dependency to pin. `build.py` emits the SEO surface
directly: canonical URLs, Open Graph and Twitter cards, JSON-LD, `sitemap.xml`, `robots.txt`,
`llms.txt` and the `_headers` file, all derived from `pages.toml` so they cannot disagree about what
is published.

It deploys as an **assets-only Cloudflare Worker** — no `main`, no script, no bindings. Response
headers therefore come only from `_headers`; there is no Worker code to set them in.

Styling is the **m7kni design system**: `static/styles/tokens.css` is its token files concatenated
verbatim, and `trustheader.css` is the only thing that composes them.

## Working on it

```bash
pip install .                                # metadata only; build.py needs nothing
npm ci                                       # wrangler

python build.py                              # -> site/
python -m unittest discover -s tests -v      # generator + assertions about the built HTML
npm run build                                # wrangler dry-run — read the output, not the exit code

python3 -m http.server 8000 --directory site # preview the built site
bash scripts/render-images.sh                # after editing og-trustheader.svg or favicon.svg
```

The preview server does not apply `_headers`, so it will not catch a CSP the real edge would enforce.

## Deploying

Push to `main`. `.github/workflows/deploy.yml` builds the site, runs the gate, reads the Cloudflare
deploy credential from OpenBao (no secret is stored in this repo), then deploys the Worker and its
assets. Pull requests run the gate without deploying.

**Nothing is provisioned yet.** The `trustheader.app` zone must exist, and the OpenBao role
`trustheader-website` must be onboarded per
`the operator runbook`, before the first deploy can succeed.

## The design

The approved design is `MarketingPage.dc.html` in the "TrustHeader marketing landing page" Claude
Design project. It is the spec; its values are final.

Before reading or changing anything here, read **`AGENTS.md`** — it records the decisions, the three
approved deviations from the design, the deliberate omissions, and the traps.
