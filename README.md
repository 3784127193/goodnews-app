# Good Only — Only Good News ☀️

> A warm corner of the internet that shows **only good things happening in the world** — real, verifiable, source-linked stories, auto-curated from public RSS feeds every 6 hours.

- **Live app (GitHub Pages, HTTPS):** https://3784127193.github.io/goodnews-app/
- **Built for:** [poidh bounty #1627](https://poidh.xyz/base/bounty/1627) — bounty backlink is included both in the top ribbon/header, hero CTAs, dedicated banner and footer.
- **License:** MIT (see [LICENSE](LICENSE))

![Good Only screenshot](https://raw.githubusercontent.com/3784127193/goodnews-app/main/screenshot.png)

## Features

- **Real, verifiable content only**: every story comes straight from a public RSS feed and links out to the original publisher article (`target="_blank"`, no fake stories, no fabricated URLs).
- **Five curated categories** (with Chinese labels alongside English):
  - Science 科学突破 · Environment 环境 · Kindness 善举 · Community 社区 · Health 健康
- **Search, sorting, saved list**: instant live search (`/` keyboard shortcut), category pill counts, sort modes, and a localStorage-backed **★ Saved** list (no account, no sign-up).
- **Individual story pages via URL hash**: clicking any card (or opening `https://3784127193.github.io/goodnews-app/#s=<id>`) opens a rich detail card with full summary, publisher link, **Copy story link**, native Share, and **Report a problem** link. Story IDs are SHA-1 prefixes of canonical article URLs so shared links survive re-sorts.
- **Dark / light warm editorial theme**, fully responsive for mobile and desktop, graceful gradient cover art when a publisher does not provide an RSS image.
- **Transparency ledger & "How we filter" modal**: shows live filter telemetry per refresh and the health/fetch/kept counts of every RSS feed, plus the exact clickbait rules and honest limitations.
- **Community participation**: one-click GitHub Issue templates to **submit a good-news tip** or leave **feedback / thank-you notes** (share/tip links in header, banner and footer).
- **Open Graph card**: `og.png` (1200×630) with site title and *“This app was built for poidh bounty #1627”*, wired into `og:title`, `og:description`, `og:image`, `twitter:card`.

## Data sources (verified live)

All feeds below were tested with Python `urllib` and confirmed to return HTTP 200 RSS XML. Our initial snapshot pulls from **12 RSS endpoints across 11 publishers** (all 12/12 responded on our initial run):

| Source | Feed URL | Role |
| --- | --- | --- |
| Good Good Good | https://www.goodgoodgood.co/rss/ | Positive news, kindness, community, weekly wins (trusted curator) |
| Good News Network | https://www.goodnewsnetwork.org/feed/ | General good news, heroes, environment (trusted curator) |
| Good News Network — Health | https://www.goodnewsnetwork.org/category/health/feed/ | Dedicated health & medicine good news (trusted curator, capped) |
| Reasons to be Cheerful | https://www.reasonstobecheerful.world/feed/ | Solutions journalism, community progress (trusted curator) |
| Optimist Daily | https://www.optimistdaily.com/feed | Constructive solutions news (trusted curator) |
| The Better India | https://www.thebetterindia.com/feed/ | Positive impact & community stories from India (trusted curator) |
| Happy Eco News | https://happyeconews.com/feed/ | Environmental recovery & conservation (trusted curator) |
| NASA | https://www.nasa.gov/news-release/feed/ | Space missions & astronomy (positive-benefit keyword gate) |
| ScienceDaily | https://www.sciencedaily.com/rss/top/science.xml | Science & research breakthroughs (strict positive-benefit gate) |
| Phys.org | https://phys.org/rss-feed/ | Science & technology research (strict positive-benefit gate) |
| UN News | https://news.un.org/feed/subscribe/en/news/all/rss.xml | Global development / humanitarian progress (solutions gate) |
| Medical Xpress | https://medicalxpress.com/rss-feed/breaking/ | Medical breakthroughs (treatment/benefit gate) |

### Feeds tested but excluded (honest limitations)

- **Positive News (`https://www.positive.news/feed/`)**: returned **HTTP 403 Forbidden** to automated requests in our network tests — excluded rather than worked around. Only publicly served RSS feeds without access restrictions are used.
- **Sunny Skyz (`/feed`, `/rss`)**: returned **HTTP 404** at common feed paths.
- **HealthDay RSS (`https://consumer.healthday.com/rss/healthday.xml`)**: returned **HTTP 404**.
- Limitations of automated curation: keyword classifiers can occasionally place a story in a neighboring category, RSS teasers may be short, and publisher images belong to their owners (we always link back and attribute). Readers are encouraged to read the full original articles.

## Auto-refresh mechanism (keeps running after the bounty)

1. **GitHub Actions workflow** [`.github/workflows/refresh.yml`](.github/workflows/refresh.yml):
   - Triggers on a cron schedule **`23 */6 * * *`** (every 6 hours, forever — independent of any bounty deadline), plus manual `workflow_dispatch` and pushes to curator code.
   - Grants `contents: write` and uses the built-in `GITHUB_TOKEN` (repo Actions workflow permission is set to read/write) to commit back to `main`.
2. **Curator script** [`scripts/refresh.py`](scripts/refresh.py):
   - Pure Python 3 standard library (no `pip install` needed, fast and dependency-free).
   - Fetches all RSS feeds concurrently, cleans HTML, normalizes URLs (strips `utm_*` trackers) and parses dates to UTC.
   - Applies layered curation:
     - Non-news exclusion (horoscopes, recipes, gift guides, sponsored posts, obituaries, podcast transcripts).
     - Clickbait blocklist (`you won't believe`, `mind-blowing`, `miracle cure`, `scientists baffled`, `shocking`, ≥2 exclamation marks, 4+ consecutive ALL-CAPS words).
     - Negative/doom filter with **mitigation awareness** (so “vaccine prevents outbreak” passes while “missile strike kills…” is rejected).
     - Positive-benefit gate required for general-interest feeds.
     - Category classifier into the 5 buckets, URL + fuzzy title dedup (62% token Jaccard), per-source caps for diversity.
   - Writes `data/stories.json` including per-source health and filter telemetry, and commits it back only when changed.
3. **Frontend** fetches `data/stories.json` with cache-busting on every page load.

## Run locally

```bash
# 1. (Optional) run filter unit tests
python -m unittest discover -s tests -v

# 2. Generate/refresh the dataset (Python 3.10+, stdlib only)
# If you are behind a local proxy:
# export HTTP_PROXY=http://127.0.0.1:10809 HTTPS_PROXY=http://127.0.0.1:10809
python scripts/refresh.py

# 3. Serve the site locally
python -m http.server 8000
# open http://localhost:8000
```

## Project structure

```
index.html          # App shell + Open Graph / Twitter card tags
styles.css          # Warm editorial design system, light/dark, responsive
app.js              # Search, filters, bookmarks, hash deep-links (#s=<id>), modals
data/stories.json   # Curated snapshot + transparency telemetry
scripts/refresh.py  # RSS fetcher, clickbait/doom filters, categorizer
tests/test_refresh.py # stdlib unittest suite run in GitHub Actions on every refresh
.github/workflows/refresh.yml  # 6-hourly cron workflow that commits fresh data
.github/ISSUE_TEMPLATE/        # Story tip & feedback issue templates
tools/og.html       # Source HTML used to capture og.png (1200×630)
og.png              # Open Graph share image
screenshot.png      # Desktop screenshot (1280×800) of the live app
```

## Contributing

- Open a **story-tip issue** with a real article link (and optionally a new RSS feed URL) — reviewed feeds can be added to `SOURCES` in `scripts/refresh.py`.
- Pull requests improving filter rules (with new unit tests in `tests/test_refresh.py`) or UI accessibility are welcome. Keep the app dependency-light, fast and open-source.
