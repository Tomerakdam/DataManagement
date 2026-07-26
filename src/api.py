"""
REST API for the Android app. Exposes the same queries as the CLI app.

Run:   py src/api.py     (listens on 0.0.0.0:5000)

Android emulator reaches it at http://10.0.2.2:5000
A physical phone uses http://<your PC's LAN IP>:5000 (same Wi-Fi).
"""
from flask import Flask, jsonify, request
import psycopg2
import psycopg2.extras

DB = dict(dbname="nyc_food", user="app", password="app", host="localhost")
app = Flask(__name__)


def q(sql, params=()):
    with psycopg2.connect(**DB) as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, params)
            return cur.fetchall()


@app.get("/")
def index():
    return jsonify({"endpoints": ["/restaurants?q=<name>", "/restaurants/<camis>",
                                  "/restaurants/find?street=&boro=&cuisine=&grade=&max_score=",
                                  "/restaurants/map?limit=<n>",
                                  "/boroughs/worst?boro=<borough>", "/cuisines/grades",
                                  "/quality",
                                  "/outdoor/comparison", "/violations/critical"]})


@app.get("/restaurants")
def search():
    name = request.args.get("q", "").strip()
    if not name:
        return jsonify([])
    rows = q("""
        SELECT r.camis, r.dba, r.boro, c.name AS cuisine,
               round(similarity(r.dba, upper(%s))::NUMERIC, 2)::FLOAT AS sim
        FROM restaurant r LEFT JOIN cuisine c USING (cuisine_id)
        WHERE r.dba %% upper(%s) OR r.dba ILIKE '%%' || %s || '%%'
        ORDER BY sim DESC NULLS LAST, r.dba
        LIMIT 25;""", (name, name, name))
    return jsonify(rows)


@app.get("/restaurants/find")
def find():
    street = request.args.get("street", "").strip()
    boro = request.args.get("boro", "").strip().title()
    cuisine = request.args.get("cuisine", "").strip()
    grade = request.args.get("grade", "").strip().upper()
    max_score = request.args.get("max_score", "").strip()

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
        if not max_score.isdigit():
            return jsonify({"error": "max_score must be an integer"}), 400
        conds.append("l.score <= %s")
        params.append(int(max_score))
    where = ("WHERE " + " AND ".join(conds)) if conds else ""

    return jsonify(q(f"""
        WITH latest AS (      -- most recent GRADED inspection per restaurant
            SELECT DISTINCT ON (camis) camis, inspection_date, score, grade
            FROM inspection
            WHERE grade IS NOT NULL
            ORDER BY camis, inspection_date DESC
        )
        SELECT r.camis, r.dba, r.street, r.boro, c.name AS cuisine,
               l.grade, l.score, l.inspection_date::TEXT AS date
        FROM latest l
        JOIN restaurant r USING (camis)
        LEFT JOIN cuisine c USING (cuisine_id)
        {where}
        ORDER BY l.score ASC NULLS LAST, r.dba
        LIMIT 20;""", params))


@app.get("/restaurants/map")
def map_points():
    """Restaurants with coordinates + their latest grade/score, for the map screen."""
    limit = request.args.get("limit", "800").strip()
    if not limit.isdigit():
        return jsonify({"error": "limit must be an integer"}), 400
    limit = min(int(limit), 3000)

    return jsonify(q("""
        WITH latest AS (      -- most recent GRADED inspection per restaurant
            SELECT DISTINCT ON (camis) camis, score, grade
            FROM inspection
            WHERE grade IS NOT NULL
            ORDER BY camis, inspection_date DESC
        )
        SELECT r.camis, r.dba, r.latitude::FLOAT, r.longitude::FLOAT,
               l.score, l.grade
        FROM latest l
        JOIN restaurant r USING (camis)
        WHERE r.latitude IS NOT NULL AND r.longitude IS NOT NULL
          -- keep obvious geocoding errors off the map
          AND r.latitude BETWEEN 40.4 AND 41.0
          AND r.longitude BETWEEN -74.3 AND -73.6
        ORDER BY r.camis
        LIMIT %s;""", (limit,)))


@app.get("/restaurants/<int:camis>")
def detail(camis):
    rest = q("""
        SELECT r.camis, r.dba, r.boro, r.building, r.street, r.zipcode,
               c.name AS cuisine
        FROM restaurant r LEFT JOIN cuisine c USING (cuisine_id)
        WHERE r.camis = %s;""", (camis,))
    if not rest:
        return jsonify({"error": "not found"}), 404
    out = dict(rest[0])

    inspections = q("""
        SELECT i.inspection_id, i.inspection_date::TEXT AS date,
               i.inspection_type AS type, i.score, i.grade
        FROM inspection i WHERE i.camis = %s
        ORDER BY i.inspection_date DESC;""", (camis,))
    viol = q("""
        SELECT iv.inspection_id, vc.code, vc.description, vc.critical
        FROM inspection_violation iv
        JOIN violation_code vc USING (code)
        JOIN inspection i USING (inspection_id)
        WHERE i.camis = %s;""", (camis,))
    by_insp = {}
    for v in viol:
        by_insp.setdefault(v["inspection_id"], []).append(
            {"code": v["code"], "description": v["description"], "critical": v["critical"]})
    for i in inspections:
        i["violations"] = by_insp.get(i.pop("inspection_id"), [])
    out["inspections"] = inspections

    outdoor = q("""
        SELECT o.seating_interest, o.approved_sidewalk, o.approved_roadway,
               o.qualify_alcohol
        FROM restaurant_outdoor_link l
        JOIN outdoor_application o USING (app_id)
        WHERE l.camis = %s LIMIT 1;""", (camis,))
    out["outdoor"] = dict(outdoor[0]) if outdoor else None
    return jsonify(out)


@app.get("/boroughs/worst")
def worst_in_borough():
    """CLI feature 3: dirtiest restaurants in a borough (avg score, min 2 inspections)."""
    boro = request.args.get("boro", "").strip().title()
    if not boro:
        return jsonify({"error": "boro is required"}), 400
    # same SQL as app.py q3; round() is cast to FLOAT because jsonify
    # cannot serialize psycopg2's Decimal
    return jsonify(q("""
        SELECT r.dba, c.name AS cuisine,
               round(avg(i.score), 1)::FLOAT AS avg_score,
               count(i.inspection_id) AS inspections
        FROM restaurant r
        JOIN inspection i USING (camis)
        LEFT JOIN cuisine c USING (cuisine_id)
        WHERE r.boro = %s AND i.score IS NOT NULL
        GROUP BY r.camis, r.dba, c.name
        HAVING count(i.inspection_id) >= 2
        ORDER BY avg_score DESC
        LIMIT 10;""", (boro,)))


@app.get("/cuisines/grades")
def cuisine_grades():
    """CLI feature 4: grade distribution by cuisine (min 10 graded inspections)."""
    return jsonify(q("""
        SELECT c.name AS cuisine,
               count(*) FILTER (WHERE i.grade = 'A') AS a,
               count(*) FILTER (WHERE i.grade = 'B') AS b,
               count(*) FILTER (WHERE i.grade = 'C') AS c,
               round(100.0 * count(*) FILTER (WHERE i.grade = 'A')
                     / count(*), 1)::FLOAT AS pct_a
        FROM inspection i
        JOIN restaurant r USING (camis)
        JOIN cuisine c USING (cuisine_id)
        WHERE i.grade IN ('A','B','C')
        GROUP BY c.name
        HAVING count(*) >= 10
        ORDER BY pct_a DESC;"""))


@app.get("/quality")
def data_quality():
    """CLI feature 7: missing-value counts + entity-resolution match audit."""
    missing = q("""
        SELECT 'inspection.score'  AS field, count(*) FILTER (WHERE score  IS NULL) AS missing,
               count(*) AS total FROM inspection
        UNION ALL
        SELECT 'inspection.grade', count(*) FILTER (WHERE grade IS NULL), count(*) FROM inspection
        UNION ALL
        SELECT 'restaurant.phone', count(*) FILTER (WHERE phone IS NULL), count(*) FROM restaurant
        UNION ALL
        SELECT 'restaurant.zipcode', count(*) FILTER (WHERE zipcode IS NULL), count(*) FROM restaurant;""")
    match_audit = q("""
        SELECT match_method, count(*) AS links,
               round(avg(similarity), 3)::FLOAT AS avg_similarity
        FROM restaurant_outdoor_link GROUP BY match_method;""")
    return jsonify({"missing_values": missing, "match_audit": match_audit})


@app.get("/outdoor/comparison")
def outdoor_comparison():
    return jsonify(q("""
        WITH latest AS (
            SELECT DISTINCT ON (camis) camis, score, grade
            FROM inspection WHERE score IS NOT NULL
            ORDER BY camis, inspection_date DESC)
        SELECT CASE WHEN l.camis IS NULL THEN 'no outdoor dining'
                    ELSE 'has outdoor dining' END AS segment,
               count(*) AS restaurants,
               round(avg(latest.score), 1)::FLOAT AS avg_latest_score,
               round(100.0 * count(*) FILTER (WHERE latest.grade='A')
                     / count(*), 1)::FLOAT AS pct_grade_a
        FROM latest
        LEFT JOIN (SELECT DISTINCT camis FROM restaurant_outdoor_link) l USING (camis)
        GROUP BY segment;"""))


@app.get("/violations/critical")
def critical():
    return jsonify(q("""
        SELECT vc.code, vc.description, count(*) AS occurrences,
               count(DISTINCT i.camis) AS restaurants_affected
        FROM inspection_violation iv
        JOIN violation_code vc USING (code)
        JOIN inspection i USING (inspection_id)
        WHERE vc.critical
        GROUP BY vc.code, vc.description
        ORDER BY occurrences DESC LIMIT 10;"""))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
