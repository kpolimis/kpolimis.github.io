# kpolimis.github.io — Architecture Analysis

Quarto-based personal portfolio and data blog, published to GitHub Pages
(kivanpolimis.com). Content splits into light blog posts and heavy technical
analyses whose data pipelines run locally/on the Apollo homelab, never in CI.
Companion doc: [ARCHITECTURE.md](../../ARCHITECTURE.md) (mental model);
this file is the architecture-book entry.

## System context

```mermaid
flowchart LR
    subgraph External sources
        BREF[Basketball-Reference]
        FBREF[FBref / soccerdata]
        FOOTY[footy package\nprivate git, pinned SHA]
    end

    subgraph Local / Apollo
        PIPE[Post pipelines\nfetch → parse → model]
        CACHE[(HTML cache ~26 GB\nApollo + external drive)]
        FREEZE[(_freeze/ cache\ncommitted)]
    end

    subgraph GitHub
        REPO[main branch]
        CI[publish.yml\nlint → pytest → render]
        PAGES[gh-pages branch]
    end

    READER([Reader\nkivanpolimis.com])

    BREF -->|rate-limited scrape\n+ VPN rotation| PIPE
    FBREF --> PIPE
    FOOTY --> PIPE
    PIPE <--> CACHE
    PIPE -->|quarto render --execute| FREEZE
    FREEZE -->|git commit| REPO
    REPO --> CI
    CI -->|quarto render\nfrom freeze only| PAGES
    PAGES --> READER
```

The load-bearing boundary is between "execution" (local, has data and
credentials) and "publication" (CI, has neither). The committed `_freeze/`
cache is the only thing that crosses it.

## Component / data flow (stockton-durability, the largest pipeline)

```mermaid
flowchart TD
    GL[fetch_bref_data.py\ngame logs, 2,067 players] --> GLP[(game_logs.parquet)]
    GLP --> IDX[build_player_game_index]
    IDX --> FQS[fetch_quarter_splits.py\nPBP scrape + parse\n--cache-only / --force-reparse]
    FQS <--> HC[(html_cache/quarter\n66k files)]
    FQS --> QS[(quarter_splits_pg/pf/e8/e9\n.parquet)]
    QS --> AUDIT[audit_parquet.py\nnull/zero checks,\nHTML round-trip sample]
    QS --> AQS[analyze_quarter_splits.py\npermutation tests E1–E9]
    GLP --> AD[analyze_durability.py\ncohort selection]
    AD --> COMPS[(pg/pf_comparators.csv)]
    COMPS --> FQS
    AQS --> FIGS[(figures + permutation\nparquets)]
    FIGS --> QMD[index.qmd / audit.qmd]
    AUDIT -.gates.-> QMD
    QMD -->|freeze-post| FRZ[(_freeze/)]
```

## Six-dimension analysis

| Dimension | Rating (1–5) | Assessment |
|---|---|---|
| Reliability | 4 | CI gates publish on ruff + pytest (root suite; the durability pipeline has its own 150-test suite). Freeze cache decouples publish from flaky data sources. Main residual risk: stale-freeze shipping (issue #36) — code edits don't force re-execution. |
| Observability | 2 | CI logs and scraper logging (rate-limit/backoff events, incremental-save counts) only. No uptime/error monitoring on the published site, no alerting; failures surface when a human looks at the Actions tab. Progress emails exist for long fetches (`send_progress_email.py`). |
| Maintainability | 4 | Posts are self-contained mini-projects with clear ownership of data and scripts; Makefile encodes every workflow; ARCHITECTURE.md + DATA_LOCATIONS.md + per-post README/CHANGELOG. Legacy Pelican migration artifacts still linger in old posts. |
| Security | 4 | Static site — no runtime attack surface. CI actions are SHA-pinned; public source export is a fail-closed allowlist; no secrets in repo (scraper uses no credentials; email creds resolved outside the repo). Residual: third-party gh-pages action with `contents: write`. |
| Scalability | 3 | Fine for its purpose. Scrape throughput is capped by BRef (~20 req/min, multi-day fetches mitigated by caching + Apollo offload); site build time grows with post count but freeze keeps renders fast. Not designed for multi-author or high-change-rate use. |
| MLOps maturity | 3 | Strong for a blog: versioned data artifacts, deterministic re-parse from immutable HTML cache, audit script with invariant checks, permutation-test outputs stored as parquets. No experiment tracking, no automated retraining/refresh schedule, data versioning is "commit the parquet". |

## Notable decisions

1. **Freeze-as-contract** — CI renders exclusively from committed `_freeze/`
   output, so publishing requires neither the 26 GB HTML cache nor private
   packages. Cost: a gated-but-manual re-freeze step after analysis changes.
2. **Scrape hygiene as a first-class feature** — every response path sleeps
   (including 404s), 429/403 back off exponentially, hard blocks rotate VPN,
   and `--cache-only` guarantees a network-free re-parse. This is what makes
   the immutable-cache reproducibility story work.
3. **Fail-closed source export** — the publish workflow ships a public source
   tree from an explicit `git ls-files` allowlist; anything new is private by
   default.
