# The discovery surface and security.txt

Conventions shared with the other M7KNI sites. **Keep them in step rather than improving them
locally**.
`tests/test_site_contract.py` pins the ones that can drift silently.

- **`robots.txt`**: a wildcard group plus 13 named AI crawlers (`build.py`'s `AI_CRAWLERS`), each
  with its own `Allow` and its own `Content-Signal`. Per RFC 9309 a crawler with its own group reads **only** that
  group, so directives are repeated rather than inherited - dropping a group's `Content-Signal`
  leaves it silently ungoverned while the file-wide count still looks right, which is why the test
  asserts per group.
- **`Link` response header**: `</llms.txt>; rel="describedby"` + `</sitemap.xml>; rel="sitemap"`.
  `describedby` is the one relation of the four agent-readiness checkers accept that is true here -
  `api-catalog`, `service-desc` and `service-doc` all promise an API this domain does not have.
- **`Content-Signal` response header**, repeating robots.txt for a crawler that never fetches it.
- **`llms.txt`**: H1, blockquote summary, `## Pages`, `## Notes`.
- **`sitemap.xml`**: `<loc>` plus `<lastmod>` from the page source's last git commit date
  (`build.py` raises if git has none). It emits no
  `changefreq` or `priority`, because Google ignores both outright.
- **JSON-LD**: one `@id`-addressed `Organization` (`https://m7kni.com/#organization`, the same node
  m7kni.com publishes), referenced as `publisher` by both `WebSite` and `SoftwareApplication`. A
  repeated inline publisher stub is two anonymous nodes no consumer can join up.
- **Icons**: SVG plus a 32x32 PNG fallback plus the touch icon. The raster is not redundant - feed
  readers, unfurlers and some crawlers only look for a PNG.
- **OG/Twitter**: full card including `og:image` and its dimensions.

## security.txt is zone config, deliberately

**Do not add `static/.well-known/security.txt`.** The zone serves it through Cloudflare's managed
security.txt, which is not a build artefact.

**Both layers at once produce an inconsistent answer, not a redundant one.** Measured with the asset
and the edge feature carrying different `Expires` values, the first request returned the file and
every later one returned the edge copy.

The cost of this choice, accepted knowingly: the file is invisible to the repository, to code review
and to every test here.
