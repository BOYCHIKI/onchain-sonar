# Onchain Sonar: landing page

Static site (HTML + CSS + a tiny JS file). No build step, no third-party requests.

```
site/
  index.html   style.css   main.js   favicon.svg
  _headers                    # security + cache headers (Cloudflare Pages / Netlify)
  assets/                     # optimised WebP screenshots + og.png (1200x630)
```

## Preview locally
```powershell
python -m http.server 8899 --directory site
# open http://127.0.0.1:8899
```

## Deploy free on Cloudflare Pages
1. Cloudflare dashboard -> Workers & Pages -> Create -> Pages -> Connect to Git -> pick the repository (private repos work).
2. Framework preset: **None**. Build command: *(empty)*. Build output directory: **site**.
3. Deploy. You get `https://<project>.pages.dev`. Add a custom domain later under *Custom domains*.

## Before going public
- Link to the repository: in `index.html`, find the `id="gh"` button, set its `href`, and remove the `hidden` attribute (only when the repository is public, otherwise the link shows a 404).
- Set absolute URLs for `og:image` once the final domain is known (social previews need an absolute URL).
- Screenshots show example data from a running Sonar. Re-capture them with `tools/capture.ps1` if the UI changes.

## SEO after you buy the domain

These need the real domain, so add them once you have it (replace `example.com`):

- In `index.html` `<head>`: `<link rel="canonical" href="https://example.com/">`, `og:url`, and make `og:image` / `twitter:image` absolute (`https://example.com/assets/og.png`). Social cards often ignore relative image URLs.
- `sitemap.xml` with the single page, and a `Sitemap: https://example.com/sitemap.xml` line in `robots.txt`.
- Add the domain to Google Search Console and submit the sitemap.
