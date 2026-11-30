# example-publisher — sources

Neutral placeholder identity shipped with Motion Studio for the social-short
template. Replace it with your own publisher folder (see `brand.json` → notes).

| File | Source | Licence |
|---|---|---|
| `logo/mark.svg`, `logo/mark-white.svg` | drawn for this repository | Apache-2.0 (repository licence) |
| `logo/*.png` | rendered from the same geometry; the lockup text uses Alexandria | Apache-2.0; font under SIL OFL 1.1 |
| `fonts/Alexandria-*.woff2` | byte-identical to `templates/tech-news-ar/assets/fonts/` | SIL OFL 1.1 (`fonts/OFL-Alexandria.txt`) |

`SHA256SUMS` lists every logo and font file. Regenerate it after any change:

```bash
cd assets/brand/<id> && find logo fonts -type f ! -name '*.txt' | sort | xargs sha256sum > SHA256SUMS
```
