"""
ETL pipeline: raw CSVs -> clean, normalized PostgreSQL database.

Phases
------
1. STAGE      raw CSVs loaded as-is into staging tables (all TEXT).
2. CLEAN +    trim/normalize text, canonicalize boroughs, parse dates,
   NORMALIZE  convert sentinel values ('', 'N/A', 'Not Yet Graded') to NULL,
              split the denormalized inspections file into
              restaurant / inspection / violation_code / inspection_violation.
3. DEDUP      exact duplicate rows removed via SELECT DISTINCT;
              inspection events deduped by the natural key
              (camis, inspection_date, inspection_type).
4. INTEGRATE  entity resolution between the two sources (no shared key):
                pass 1: exact match on (zip, building, normalized name)
                pass 2: fuzzy match - same zip + same building +
                        trigram similarity(name) >= 0.55
              every accepted match is recorded in restaurant_outdoor_link
              with its method + similarity so it can be audited.

Usage:  python src/etl.py
"""
import csv
import os
import sys
import psycopg2

DB = dict(dbname="nyc_food", user="app", password="app", host="localhost")
RAW = os.path.join(os.path.dirname(__file__), "..", "data", "raw")
SCHEMA = os.path.join(os.path.dirname(__file__), "..", "sql", "schema.sql")

BORO_MAP = {"MANHATTAN": "Manhattan", "BROOKLYN": "Brooklyn", "QUEENS": "Queens",
            "BRONX": "Bronx", "STATEN ISLAND": "Staten Island",
            "0": "Unknown", "": "Unknown", "MISSING": "Unknown"}


def read_csv(name):
    path = os.path.join(RAW, name)
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        # normalize header names: lowercase, spaces -> underscores
        for row in reader:
            yield {(k or "").strip().lower().replace(" ", "_"): (v or "").strip()
                   for k, v in row.items()}


def stage(cur):
    print("[1/4] staging raw files ...")
    cur.execute("""
        DROP TABLE IF EXISTS stg_inspections;
        CREATE TABLE stg_inspections (
            camis TEXT, dba TEXT, boro TEXT, building TEXT, street TEXT,
            zipcode TEXT, phone TEXT, cuisine_description TEXT,
            inspection_date TEXT, action TEXT, violation_code TEXT,
            violation_description TEXT, critical_flag TEXT, score TEXT,
            grade TEXT, grade_date TEXT, inspection_type TEXT,
            latitude TEXT, longitude TEXT);
        DROP TABLE IF EXISTS stg_outdoor;
        CREATE TABLE stg_outdoor (
            objectid TEXT, restaurant_name TEXT, legal_business_name TEXT,
            building TEXT, street TEXT, borough TEXT, zip TEXT,
            seating_interest TEXT, approved_sidewalk TEXT, approved_roadway TEXT,
            qualify_alcohol TEXT, sidewalk_area TEXT, roadway_area TEXT,
            submitted TEXT);
    """)
    ins_cols = ["camis", "dba", "boro", "building", "street", "zipcode", "phone",
                "cuisine_description", "inspection_date", "action", "violation_code",
                "violation_description", "critical_flag", "score", "grade",
                "grade_date", "inspection_type", "latitude", "longitude"]
    batch = []
    n = 0
    for row in read_csv("inspections.csv"):
        batch.append([row.get(c, "") for c in ins_cols])
        if len(batch) >= 5000:
            cur.executemany(f"INSERT INTO stg_inspections VALUES ({','.join(['%s']*len(ins_cols))})", batch)
            n += len(batch); batch = []
    if batch:
        cur.executemany(f"INSERT INTO stg_inspections VALUES ({','.join(['%s']*len(ins_cols))})", batch)
        n += len(batch)
    print(f"      stg_inspections: {n} rows")

    out_map = [("objectid", "objectid"), ("restaurant_name", "restaurant_name"),
               ("legal_business_name", "legal_business_name"),
               ("building", "bulding_number"),      # source field is misspelled
               ("street", "street"), ("borough", "borough"), ("zip", "zip"),
               ("seating_interest", "seating_interest_sidewalk"),
               ("approved_sidewalk", "approved_for_sidewalk_seating"),
               ("approved_roadway", "approved_for_roadway_seating"),
               ("qualify_alcohol", "qualify_alcohol"),
               ("sidewalk_area", "sidewalk_dimensions_area"),
               ("roadway_area", "roadway_dimensions_area"),
               ("submitted", "time_of_submission")]
    batch = []
    n = 0
    for row in read_csv("open_restaurants.csv"):
        batch.append([row.get(src, "") for _, src in out_map])
        n += 1
    cur.executemany(f"INSERT INTO stg_outdoor VALUES ({','.join(['%s']*len(out_map))})", batch)
    print(f"      stg_outdoor:     {n} rows")


def clean_and_normalize(cur):
    print("[2/4] clean + normalize ...")
    # -- cuisines --
    cur.execute("""
        INSERT INTO cuisine (name)
        SELECT DISTINCT initcap(trim(cuisine_description))
        FROM stg_inspections
        WHERE trim(coalesce(cuisine_description,'')) NOT IN ('', 'N/A')
        ON CONFLICT (name) DO NOTHING;
    """)

    # -- restaurants: one row per CAMIS (latest non-empty attributes) --
    cur.execute("""
        INSERT INTO restaurant (camis, dba, boro, building, street, zipcode,
                                phone, cuisine_id, latitude, longitude)
        SELECT DISTINCT ON (camis)
               camis::BIGINT,
               upper(trim(dba)),
               coalesce(%s_map.canon, 'Unknown'),
               nullif(trim(building), ''),
               nullif(upper(trim(street)), ''),
               CASE WHEN trim(zipcode) ~ '^[0-9]{5}$' THEN trim(zipcode) END,
               CASE WHEN regexp_replace(phone,'\\D','','g') ~ '^[0-9]{10}$'
                    THEN regexp_replace(phone,'\\D','','g') END,
               c.cuisine_id,
               CASE WHEN nullif(trim(latitude), '')::NUMERIC  BETWEEN 40.4 AND 41.0
                    THEN nullif(trim(latitude), '')::NUMERIC  END,
               CASE WHEN nullif(trim(longitude), '')::NUMERIC BETWEEN -74.3 AND -73.6
                    THEN nullif(trim(longitude), '')::NUMERIC END
        FROM stg_inspections s
        LEFT JOIN (VALUES ('MANHATTAN','Manhattan'),('BROOKLYN','Brooklyn'),
                          ('QUEENS','Queens'),('BRONX','Bronx'),
                          ('STATEN ISLAND','Staten Island')) AS %s_map(raw, canon)
               ON upper(trim(s.boro)) = %s_map.raw
        LEFT JOIN cuisine c ON c.name = initcap(trim(s.cuisine_description))
        WHERE trim(camis) ~ '^[0-9]+$' AND trim(coalesce(dba,'')) <> ''
        ORDER BY camis, inspection_date DESC;
    """ % ("boro", "boro", "boro"))
    cur.execute("SELECT count(*) FROM restaurant")
    print(f"      restaurant:  {cur.fetchone()[0]}")

    # -- inspections: collapse violation-level rows into events, dedup by natural key --
    cur.execute("""
        INSERT INTO inspection (camis, inspection_date, inspection_type, action,
                                score, grade, grade_date)
        SELECT DISTINCT ON (camis::BIGINT, inspection_date::DATE, trim(inspection_type))
               camis::BIGINT,
               inspection_date::DATE,
               nullif(trim(inspection_type), ''),
               nullif(trim(action), ''),
               nullif(trim(score), '')::INT,
               CASE WHEN trim(grade) IN ('A','B','C','P','Z','N') THEN trim(grade) END,
               nullif(trim(grade_date), '')::DATE
        FROM stg_inspections
        WHERE trim(camis) ~ '^[0-9]+$'
          AND trim(coalesce(inspection_date,'')) <> ''
          AND camis::BIGINT IN (SELECT camis FROM restaurant)
        ORDER BY camis::BIGINT, inspection_date::DATE, trim(inspection_type),
                 nullif(trim(score),'')::INT DESC NULLS LAST;
    """)
    cur.execute("SELECT count(*) FROM inspection")
    print(f"      inspection:  {cur.fetchone()[0]}")

    # -- violation catalog: latest description wins; critical if EVER flagged critical --
    cur.execute("""
        INSERT INTO violation_code (code, description, critical)
        SELECT DISTINCT ON (trim(violation_code))
               trim(violation_code),
               trim(violation_description),
               bool_or(upper(trim(critical_flag)) = 'CRITICAL')
                   OVER (PARTITION BY trim(violation_code))
        FROM stg_inspections
        WHERE trim(coalesce(violation_code,'')) <> ''
          AND trim(coalesce(violation_description,'')) <> ''
        ORDER BY trim(violation_code), inspection_date DESC;
    """)

    # -- violations per inspection (M:N), duplicates removed by DISTINCT --
    cur.execute("""
        INSERT INTO inspection_violation (inspection_id, code)
        SELECT DISTINCT i.inspection_id, trim(s.violation_code)
        FROM stg_inspections s
        JOIN inspection i
          ON i.camis = s.camis::BIGINT
         AND i.inspection_date = s.inspection_date::DATE
         AND coalesce(i.inspection_type,'') = coalesce(nullif(trim(s.inspection_type),''),'')
        WHERE trim(coalesce(s.violation_code,'')) <> ''
          AND trim(s.camis) ~ '^[0-9]+$';
    """)
    cur.execute("SELECT count(*) FROM inspection_violation")
    print(f"      inspection_violation: {cur.fetchone()[0]}")

    # -- outdoor applications --
    cur.execute("""
        INSERT INTO outdoor_application (app_id, restaurant_name, legal_business_name,
               building, street, borough, zipcode, seating_interest,
               approved_sidewalk, approved_roadway, qualify_alcohol,
               sidewalk_area_sqft, roadway_area_sqft, submitted_at)
        SELECT DISTINCT ON (objectid::BIGINT)
               objectid::BIGINT,
               upper(trim(restaurant_name)),
               nullif(upper(trim(legal_business_name)), ''),
               nullif(trim(building), ''),
               nullif(upper(trim(street)), ''),
               initcap(trim(borough)),
               CASE WHEN trim(zip) ~ '^[0-9]{5}$' THEN trim(zip) END,
               CASE WHEN lower(trim(seating_interest)) IN
                         ('sidewalk','roadway','both','openstreets')
                    THEN lower(trim(seating_interest)) END,
               lower(trim(approved_sidewalk)) = 'yes',
               lower(trim(approved_roadway))  = 'yes',
               lower(trim(qualify_alcohol))   = 'yes',
               nullif(trim(sidewalk_area), '')::NUMERIC,
               nullif(trim(roadway_area), '')::NUMERIC,
               nullif(trim(submitted), '')::TIMESTAMP
        FROM stg_outdoor
        WHERE trim(objectid) ~ '^[0-9]+$'
          AND trim(coalesce(restaurant_name,'')) <> '';
    """)
    cur.execute("SELECT count(*) FROM outdoor_application")
    print(f"      outdoor_application: {cur.fetchone()[0]}")


def integrate(cur):
    print("[3/4] entity resolution (restaurant <-> outdoor application) ...")
    # normalize names for matching: strip legal suffixes & punctuation
    norm = """regexp_replace(
                 regexp_replace(upper(%s), '\\m(LLC|INC|CORP|CO|NYC|RESTAURANT)\\M', '', 'g'),
                 '[^A-Z0-9 ]', '', 'g')"""
    # pass 1: exact address + exact normalized name
    cur.execute(f"""
        INSERT INTO restaurant_outdoor_link (camis, app_id, match_method, similarity)
        SELECT r.camis, o.app_id, 'exact_address', 1.0
        FROM restaurant r
        JOIN outdoor_application o
          ON r.zipcode = o.zipcode
         AND r.building = o.building
         AND trim({norm % 'r.dba'}) = trim({norm % 'o.restaurant_name'});
    """)
    cur.execute("SELECT count(*) FROM restaurant_outdoor_link")
    exact = cur.fetchone()[0]
    print(f"      pass 1 (exact):  {exact} links")

    # pass 2: same borough + building (robust to missing zipcodes),
    #         fuzzy name via pg_trgm; best candidate per application
    cur.execute(f"""
        INSERT INTO restaurant_outdoor_link (camis, app_id, match_method, similarity)
        SELECT DISTINCT ON (o.app_id) r.camis, o.app_id, 'fuzzy_name',
               round(similarity({norm % 'r.dba'}, {norm % 'o.restaurant_name'})::NUMERIC, 3)
        FROM outdoor_application o
        JOIN restaurant r
          ON r.boro = o.borough
         AND r.building = o.building
        WHERE similarity({norm % 'r.dba'}, {norm % 'o.restaurant_name'}) >= 0.55
          AND NOT EXISTS (SELECT 1 FROM restaurant_outdoor_link l WHERE l.app_id = o.app_id)
        ORDER BY o.app_id,
                 similarity({norm % 'r.dba'}, {norm % 'o.restaurant_name'}) DESC;
    """)
    cur.execute("SELECT count(*) FROM restaurant_outdoor_link WHERE match_method='fuzzy_name'")
    print(f"      pass 2 (fuzzy):  {cur.fetchone()[0]} links")
    cur.execute("""SELECT count(*) FROM outdoor_application o
                   WHERE NOT EXISTS (SELECT 1 FROM restaurant_outdoor_link l
                                     WHERE l.app_id = o.app_id)""")
    print(f"      unmatched applications: {cur.fetchone()[0]} (kept, not force-matched)")


def quality_report(cur):
    print("[4/4] data-quality summary ...")
    for label, q in [
        ("inspections without score",  "SELECT count(*) FROM inspection WHERE score IS NULL"),
        ("inspections without grade",  "SELECT count(*) FROM inspection WHERE grade IS NULL"),
        ("restaurants missing phone",  "SELECT count(*) FROM restaurant WHERE phone IS NULL"),
        ("restaurants missing coords", "SELECT count(*) FROM restaurant WHERE latitude IS NULL"),
    ]:
        cur.execute(q)
        print(f"      {label}: {cur.fetchone()[0]}")
    cur.execute("DROP TABLE stg_inspections; DROP TABLE stg_outdoor;")


def main():
    conn = psycopg2.connect(**DB)
    conn.autocommit = False
    cur = conn.cursor()
    with open(SCHEMA, encoding="utf-8") as f:
        cur.execute(f.read())
    stage(cur)
    clean_and_normalize(cur)
    integrate(cur)
    quality_report(cur)
    conn.commit()
    print("ETL complete.")


if __name__ == "__main__":
    main()
    sys.exit(0)
