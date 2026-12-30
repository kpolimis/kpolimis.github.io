# Architecture — kpolimis.github.io

Quarto website (personal portfolio + data blog) published to GitHub Pages at
kivanpolimis.com. This doc is the re-entry mental model: read it instead of
re-deriving the system from source.

## Three core abstractions

**1. Posts are self-contained mini-projects.** Each data post directory under
`posts/blog/` or `posts/technical/` owns its full pipeline: fetch scripts,
analysis scripts, `data/` artifacts, and (for the big ones) its own test suite
and `pyproject.toml`. Example: `posts/technical/stockton-durability/` is a
complete scrape→parse→model→figure pipeline. The site never shares pipeline
code across posts; only `posts/blog/_utils.py` is shared, and only by blog posts.

**2. The freeze cache is the publish contract.** `_freeze/` (committed) holds
executed notebook output for every data post. CI has no parquets, no `footy`
SSH access, no BRef cache — it renders from the freeze cache alone
(`execute: freeze: auto` in `_quarto.yml`). Local machines execute; CI only
lints, tests, renders, and deploys.

**3. Two-speed content.** `posts/technical/` = long-lived analyses with heavy
pipelines; `posts/blog/` = lighter posts. Both are plain Quarto listings; the
split is editorial, not technical.

## Key decisions and why

- **Committed `_freeze/` instead of CI execution** — data posts need local-only
  inputs (26 GB BRef HTML cache, private `footy` package, API credentials).
  Rendering in CI from frozen output decouples publishing from data access.
- **Publish via gh-pages branch** (`peaceiris/actions-gh-pages`), not
  `docs/` — `_site/` is disposable build output; `make clean` removes it.
- **Pipelines run locally or on Apollo (homelab), never in CI** — BRef rate
  limits (~20 req/min) make scraping a multi-hour/-day job with VPN rotation;
  see `posts/technical/stockton-durability/fetch_quarter_splits.py`.
- **Raw HTML caches live off-repo** — `data/html_cache/` (~26 GB) is archived
  on Apollo and an external drive; see `DATA_LOCATIONS.md`. Analysis parquets
  and CSVs small enough to track are committed with the post.
- **`footy` installed from a pinned git SHA** (`make bootstrap`) so blog
  builds don't drift with the upstream football repo.
- **Pelican-era content quarantined** — `.content-archive/` and
  `posts/**/*.md` are excluded from rendering in `_quarto.yml`; migrated
  posts occasionally carry legacy artifacts (see issue #87).

## Gotchas and invariants

- **Never delete `_freeze/` casually.** CI cannot re-execute data posts, so a
  missing freeze cache breaks publishing until you re-render locally and
  commit. `make clean-freeze` is gated behind `CONFIRM=yes` for this reason;
  `make clean` deliberately leaves `_freeze/` alone.
- **Editing a data post's code does not refresh its output.** `quarto render`
  without `--execute` serves the stale freeze. After changing analysis code,
  run `make freeze-post POST=<path>` and commit the updated `_freeze/` outputs
  — otherwise stale analysis ships silently (tracked as issue #36).
- **Two test suites.** Root `tests/` covers the World Cup post utilities and
  runs in CI (`pytest` at repo root). `posts/technical/stockton-durability/tests/`
  is the pipeline suite for the NBA durability series; run it from that
  directory. `make check` = ruff + root pytest.
- **BRef scraping etiquette is load-bearing.** `fetch_quarter_splits.py`
  sleeps on every response *including 404s* (pre-1996 games have no PBP page),
  backs off on 429/403, and rotates VPN on hard blocks. `--cache-only`
  guarantees zero network; `--force-reparse` re-parses everything from cache
  without deleting the output parquet.
- **The publish workflow also exports a public source tree** (manifest-driven
  `git ls-files` allowlist in `.github/workflows/publish.yml`). New file types
  are excluded by default — add patterns there if a new post type must ship
  its source.

## What would bite you if you didn't know it

The deploy path is: push to `main` → `publish.yml` (lint → pytest → `quarto
render` → gh-pages). A green local `make check` does not mean CI will render:
CI installs only `requirements.txt` + a few extras, so any post whose code
actually executes at render time (i.e., not frozen) must have its
dependencies there. When a render fails in CI but works locally, the answer
is almost always "freeze the post" rather than "add the dependency".
