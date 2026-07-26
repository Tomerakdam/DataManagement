"""
NYC Food Safety Explorer - CLI application.

The emphasis of the project is data management, so the "UI" is a simple
terminal menu; each option runs a meaningful SQL query against the
normalized PostgreSQL database.

Usage:  python src/app.py
"""
import sys
import psycopg2

DB = dict(dbname="nyc_food", user="app", password="app", host="localhost")

MENU = """
================ NYC Food Safety Explorer ================
 1) Search restaurants by name (fuzzy, pg_trgm)
 2) Restaurant profile: inspection history + violations
 3) Dirtiest restaurants in a borough (avg score, min 2 inspections)
 4) Grade distribution by cuisine
 5) Most common CRITICAL violations city-wide
 6) Outdoor dining vs hygiene (cross-source integration query)
 7) Data-quality dashboard (missing values, match audit)
 8) Find restaurants by criteria (street/boro/cuisine/grade/score)
 0) Exit
=========================================================="""


def rows_to_table(cur):
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    if not rows:
        return "(no results)"
    widths = [max(len(str(c)), max(len(str(r[i])) for r in rows)) for i, c in enumerate(cols)]
    line = "  ".join(str(c).ljust(w) for c, w in zip(cols, widths))
    sep = "-" * len(line)
    body = "\n".join("  ".join(str(v if v is not None else "-").ljust(w)
                               for v, w in zip(r, widths)) for r in rows)
    return f"{line}\n{sep}\n{body}"


def q1(cur):
    name = input("Restaurant name (or part of it): ").strip()
    cur.execute("""
        SELECT r.camis, r.dba, r.boro, c.name AS cuisine,
               round(similarity(r.dba, upper(%s))::NUMERIC, 2) AS sim
        FROM restaurant r LEFT JOIN cuisine c USING (cuisine_id)
        WHERE r.dba %% upper(%s)            -- pg_trgm similarity operator
           OR r.dba ILIKE '%%' || %s || '%%'
        ORDER BY sim DESC NULLS LAST, r.dba
        LIMIT 15;""", (name, name, name))
    print(rows_to_table(cur))


def q2(cur):
    camis = input("CAMIS id: ").strip()
    cur.execute("""
        SELECT i.inspection_date, i.inspection_type, i.score, i.grade,
               count(iv.code)                                   AS violations,
               count(*) FILTER (WHERE vc.critical)              AS critical
        FROM inspection i
        LEFT JOIN inspection_violation iv USING (inspection_id)
        LEFT JOIN violation_code vc       USING (code)
        WHERE i.camis = %s
        GROUP BY i.inspection_id, i.inspection_date, i.inspection_type, i.score, i.grade
        ORDER BY i.inspection_date DESC;""", (camis,))
    print(rows_to_table(cur))


def q3(cur):
    boro = input("Borough (e.g. Brooklyn): ").strip().title()
    cur.execute("""
        SELECT r.dba, c.name AS cuisine,
               round(avg(i.score), 1) AS avg_score,
               count(i.inspection_id) AS inspections
        FROM restaurant r
        JOIN inspection i USING (camis)
        LEFT JOIN cuisine c USING (cuisine_id)
        WHERE r.boro = %s AND i.score IS NOT NULL
        GROUP BY r.camis, r.dba, c.name
        HAVING count(i.inspection_id) >= 2
        ORDER BY avg_score DESC
        LIMIT 10;""", (boro,))
    print(rows_to_table(cur))


def q4(cur):
    cur.execute("""
        SELECT c.name AS cuisine,
               count(*) FILTER (WHERE i.grade = 'A') AS a,
               count(*) FILTER (WHERE i.grade = 'B') AS b,
               count(*) FILTER (WHERE i.grade = 'C') AS c,
               round(100.0 * count(*) FILTER (WHERE i.grade = 'A')
                     / count(*), 1) AS pct_a
        FROM inspection i
        JOIN restaurant r USING (camis)
        JOIN cuisine c USING (cuisine_id)
        WHERE i.grade IN ('A','B','C')
        GROUP BY c.name
        HAVING count(*) >= 10
        ORDER BY pct_a DESC;""")
    print(rows_to_table(cur))


def q5(cur):
    cur.execute("""
        SELECT vc.code, left(vc.description, 60) AS description,
               count(*) AS occurrences,
               count(DISTINCT i.camis) AS restaurants_affected
        FROM inspection_violation iv
        JOIN violation_code vc USING (code)
        JOIN inspection i USING (inspection_id)
        WHERE vc.critical
        GROUP BY vc.code, vc.description
        ORDER BY occurrences DESC
        LIMIT 10;""")
    print(rows_to_table(cur))


def q6(cur):
    cur.execute("""
        -- Do restaurants with approved outdoor seating score better?
        WITH latest AS (
            SELECT DISTINCT ON (camis) camis, score, grade
            FROM inspection
            WHERE score IS NOT NULL
            ORDER BY camis, inspection_date DESC
        )
        SELECT CASE WHEN l2.camis IS NULL THEN 'no outdoor dining'
                    ELSE 'has outdoor dining' END        AS segment,
               count(*)                                   AS restaurants,
               round(avg(latest.score), 1)                AS avg_latest_score,
               round(100.0 * count(*) FILTER (WHERE latest.grade = 'A')
                     / count(*), 1)                       AS pct_grade_a
        FROM latest
        LEFT JOIN (SELECT DISTINCT camis FROM restaurant_outdoor_link) l2
               USING (camis)
        GROUP BY segment;""")
    print(rows_to_table(cur))


def q7(cur):
    cur.execute("""
        SELECT 'inspection.score'  AS field, count(*) FILTER (WHERE score  IS NULL) AS missing,
               count(*) AS total FROM inspection
        UNION ALL
        SELECT 'inspection.grade', count(*) FILTER (WHERE grade IS NULL), count(*) FROM inspection
        UNION ALL
        SELECT 'restaurant.phone', count(*) FILTER (WHERE phone IS NULL), count(*) FROM restaurant
        UNION ALL
        SELECT 'restaurant.zipcode', count(*) FILTER (WHERE zipcode IS NULL), count(*) FROM restaurant;""")
    print(rows_to_table(cur))
    print()
    cur.execute("""
        SELECT match_method, count(*) AS links,
               round(avg(similarity), 3) AS avg_similarity
        FROM restaurant_outdoor_link GROUP BY match_method;""")
    print(rows_to_table(cur))


def q8(cur):
    print("Find restaurants by criteria - empty input skips a filter.")
    street = input("Street name (partial ok): ").strip()
    boro = input("Borough (e.g. Brooklyn): ").strip().title()
    cuisine = input("Cuisine (partial ok): ").strip()
    grade = input("Current grade (A/B/C): ").strip().upper()
    max_score = input("Max score: ").strip()

    conds, params = [], []
    if street:
        conds.append("r.street ILIKE '%%' || %s || '%%'")
        params.append(street)
    if boro:
        conds.append("r.boro = %s")
        params.append(boro)
    if cuisine:
        conds.append("c.name ILIKE '%%' || %s || '%%'")
        params.append(cuisine)
    if grade:
        conds.append("l.grade = %s")
        params.append(grade)
    if max_score:
        conds.append("l.score <= %s")
        params.append(int(max_score))
    where = ("WHERE " + " AND ".join(conds)) if conds else ""

    cur.execute(f"""
        WITH latest AS (      -- most recent GRADED inspection per restaurant
            SELECT DISTINCT ON (camis) camis, inspection_date, score, grade
            FROM inspection
            WHERE grade IS NOT NULL
            ORDER BY camis, inspection_date DESC
        )
        SELECT r.camis, r.dba, r.street, r.boro, c.name AS cuisine,
               l.grade, l.score, l.inspection_date
        FROM latest l
        JOIN restaurant r USING (camis)
        LEFT JOIN cuisine c USING (cuisine_id)
        {where}
        ORDER BY l.score ASC NULLS LAST, r.dba
        LIMIT 20;""", params)
    print(rows_to_table(cur))


def main():
    conn = psycopg2.connect(**DB)
    conn.autocommit = True
    cur = conn.cursor()
    actions = {"1": q1, "2": q2, "3": q3, "4": q4, "5": q5, "6": q6, "7": q7,
               "8": q8}
    while True:
        print(MENU)
        choice = input("> ").strip()
        if choice == "0":
            break
        fn = actions.get(choice)
        if fn:
            try:
                fn(cur)
            except Exception as exc:  # noqa: BLE001
                print(f"error: {exc}")
        else:
            print("unknown option")
    conn.close()


if __name__ == "__main__":
    main()
    sys.exit(0)
