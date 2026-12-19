# Data locations — Stockton POP analysis

The analysis data (`data/`) is tracked in this repository.
The raw HTML scraping cache (`data/html_cache/`, ~26 GB) is archived on Apollo only.

## html_cache archive

| Drive | Host | Path | Notes |
|-------|------|------|-------|
| backup-local (sda, WD 3.6 TB) | Apollo | `/mnt/backup-local/stockton-pop/` | Primary; full 26 GB; rsync'd 2026-12-11 |
| seagate_8tb (external, 7.3 TB) | Mac (`/Volumes/seagate_8tb`) | `stockton-pop/` | Secondary; rsync'd 2026-12-11 from backup-local |

Seagate 8 TB drive on Apollo (sdd, ST8000DM004) — **retired and physically removed 2026-12-11**.

## Analysis data (this repo)

Parquet + CSV files in `data/` are self-contained. The blog post does not require
the html_cache; it is archived for reproducibility only (re-running the scrapers).

## To regenerate data from html_cache

```bash
# On Apollo — backup-local is at /mnt/backup-local
cd /mnt/backup-local/stockton-pop
python3 fetch_bref_data.py --from-cache
```
