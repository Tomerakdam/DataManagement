# NYC Food Safety & Outdoor Dining Explorer

Data Management course project (2026b). A PostgreSQL-backed application that
integrates **two real-world NYC OpenData sources** and lets users explore the
hygiene record of New York City restaurants.

## Data sources

| # | Dataset | Portal id | Size |
|---|---------|-----------|------|
| 1 | DOHMH NYC Restaurant Inspection Results | `43nn-pn8j` | ~250K rows, denormalized |
| 2 | Open Restaurant Applications (outdoor dining) | `pitm-atqc` | ~13K rows |

Both are published on [NYC OpenData](https://opendata.cityofnewyork.us/) and
downloaded through the Socrata SODA API (no key required).

## Data management challenges addressed

1. **Integration without a shared key (entity resolution).** Source 2 has no
   CAMIS id — restaurants are matched by a two-pass strategy: exact match on
   (zip, building, normalized name), then fuzzy match with PostgreSQL's
   `pg_trgm` trigram similarity on (borough, building). Every match is stored
   in a bridge table with its method + similarity score for auditability.
2. **Denormalized input → 3NF.** Source 1 repeats restaurant and inspection
   attributes on every violation row; the ETL splits it into
   `restaurant / inspection / violation_code / inspection_violation`.
3. **Duplicates.** Exact duplicate rows and repeated inspection events are
   removed (`SELECT DISTINCT`, natural key `(camis, date, type)` + `UNIQUE`).
4. **Missing / dirty values.** Empty strings, `N/A`, invalid zipcodes and
   phones are converted to `NULL`; boroughs are canonicalized; names are
   case-normalized. Missing data is surfaced honestly in a quality dashboard.

## Setup

```bash
# 1. PostgreSQL role + database
createuser app --pwprompt          # password: app (or edit DB dict in src/*.py)
createdb -O app nyc_food
psql -d nyc_food -c "CREATE EXTENSION pg_trgm;"   # as superuser

# 2. Python deps
pip install -r requirements.txt

# 3. Data - either the real thing (recommended, ~250K rows):
python src/download_data.py
#    ... or the bundled realistic sample for a quick demo:
python src/make_sample_data.py

# 4. Build the database (schema + ETL + entity resolution)
python src/etl.py

# 5. Run the application
python src/app.py
```

## Repository layout

```
sql/schema.sql        relational schema, constraints, indexes
sql/queries.sql       representative SQL queries (with commentary)
src/download_data.py  downloads the two real datasets (Socrata API)
src/make_sample_data.py  generates realistic sample data for offline demo
src/etl.py            staging -> cleaning -> normalization -> entity resolution
src/app.py            CLI application (7 query features)
report/               project report
```

## Notes

- Scores: in DOHMH inspections a **higher score is worse** (violation points).
  Score ≤ 13 → grade A, 14–27 → B, ≥ 28 → C.
- Grades `P`/`Z` mean "grade pending"; `N` = not yet graded. Many inspections
  are legitimately ungraded — treated as `NULL`, never imputed.
