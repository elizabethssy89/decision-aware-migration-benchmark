# Third-party files

Some files in this repository were downloaded from public sources and are kept
byte-for-byte so that the v3 study can be reproduced and its frozen file hashes
(`prereg/FREEZE_v3.txt`) checked. They are **not** covered by this repository's MIT or
CC BY 4.0 licences. Each remains under its owner's terms. If you are a rights holder and
want a file removed, please open an issue.

| Path | What it is | Source and terms |
|---|---|---|
| `data/v3/public/raw/` (national files) | EIA diesel prices, Census CBSA population estimates, BLS OEWS wages, EPA volume-to-weight factors | U.S. Government works; see `data/v3/public/sources.csv` |
| `data/v3/public/raw/metros/*.html`, `*.pdf` | Published municipal and county fee schedules, rate pages and ordinances | Public government web pages and documents; URL and access date of each in `data/v3/public/sources.csv` and `data/v3/public/metro_search.csv` |
| `data/v3/public/raw/metros/*_osm_nominatim_*.json` | Geocoding results | © OpenStreetMap contributors, Open Database Licence (ODbL), https://www.openstreetmap.org/copyright |
| `data/v3/public/facility_geocodes.csv` | Facility coordinates, partly derived from the OpenStreetMap results above | Derived rows: © OpenStreetMap contributors, ODbL |
| `faults/v3/G5_search_raw/docs/ms_*.html`, `ms_*.txt` | Microsoft Learn Transact-SQL reference pages | © Microsoft; Microsoft Learn documentation terms; URLs in `faults/v3/G5_search_raw/docs/manifest.csv` |
| `faults/v3/G5_search_raw/docs/snowconvert_*.html`, `*.txt` | Snowflake SnowConvert documentation page | © Snowflake Inc.; URL in `faults/v3/G5_search_raw/docs/manifest.csv` |
| `faults/v3/G5_search_raw/issues.jsonl.gz` | 2,060 public GitHub issues (title, body, labels) from dbt-labs/dbt, dbt-labs/dbt-utils, dbt-labs/dbt-snowflake, dbt-labs/dbt-adapters and dbt-msft/dbt-sqlserver | Content by the issue authors, retrieved through the GitHub API on 2026-12-08; each record keeps its issue URL |

The `.txt` files beside the saved documentation pages are plain-text extracts made by
`scripts/v3_g5_docs_text.py`; they carry the same terms as the page they come from.
