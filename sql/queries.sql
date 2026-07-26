-- ============================================================
-- Representative SQL queries
-- (all of these are also runnable from the CLI app, src/app.py)
-- ============================================================

-- Q1. Fuzzy restaurant search using the pg_trgm GIN index.
--     Demonstrates: extension usage, similarity operator, index-backed search.
SELECT r.camis, r.dba, r.boro, c.name AS cuisine,
       round(similarity(r.dba, upper('joes piza'))::NUMERIC, 2) AS sim
FROM restaurant r LEFT JOIN cuisine c USING (cuisine_id)
WHERE r.dba % upper('joes piza')
ORDER BY sim DESC
LIMIT 15;

-- Q2. Full inspection history of one restaurant with violation counts.
--     Demonstrates: multi-way join, GROUP BY, FILTER aggregates, NULL-safe output.
SELECT i.inspection_date, i.inspection_type, i.score, i.grade,
       count(iv.code)                      AS violations,
       count(*) FILTER (WHERE vc.critical) AS critical_violations
FROM inspection i
LEFT JOIN inspection_violation iv USING (inspection_id)
LEFT JOIN violation_code vc       USING (code)
WHERE i.camis = 41000811
GROUP BY i.inspection_id, i.inspection_date, i.inspection_type, i.score, i.grade
ORDER BY i.inspection_date DESC;

-- Q3. Worst restaurants per borough by average inspection score
--     (higher score = more violation points = worse).
--     Demonstrates: HAVING, aggregation over a join, missing values excluded explicitly.
SELECT r.dba, c.name AS cuisine,
       round(avg(i.score), 1) AS avg_score,
       count(i.inspection_id) AS inspections
FROM restaurant r
JOIN inspection i USING (camis)
LEFT JOIN cuisine c USING (cuisine_id)
WHERE r.boro = 'Brooklyn' AND i.score IS NOT NULL
GROUP BY r.camis, r.dba, c.name
HAVING count(i.inspection_id) >= 2
ORDER BY avg_score DESC
LIMIT 10;

-- Q4. Grade distribution per cuisine (pivot with FILTER).
SELECT c.name AS cuisine,
       count(*) FILTER (WHERE i.grade = 'A') AS grade_a,
       count(*) FILTER (WHERE i.grade = 'B') AS grade_b,
       count(*) FILTER (WHERE i.grade = 'C') AS grade_c,
       round(100.0 * count(*) FILTER (WHERE i.grade = 'A') / count(*), 1) AS pct_a
FROM inspection i
JOIN restaurant r USING (camis)
JOIN cuisine c USING (cuisine_id)
WHERE i.grade IN ('A','B','C')
GROUP BY c.name
HAVING count(*) >= 10
ORDER BY pct_a DESC;

-- Q5. Most common critical violations and their spread across restaurants.
SELECT vc.code, vc.description,
       count(*)               AS occurrences,
       count(DISTINCT i.camis) AS restaurants_affected
FROM inspection_violation iv
JOIN violation_code vc USING (code)
JOIN inspection i USING (inspection_id)
WHERE vc.critical
GROUP BY vc.code, vc.description
ORDER BY occurrences DESC
LIMIT 10;

-- Q6. CROSS-SOURCE integration query: does approved outdoor dining
--     correlate with hygiene? Uses the entity-resolution bridge table.
--     Demonstrates: CTE, DISTINCT ON (latest inspection per restaurant),
--     LEFT JOIN semantics for segmentation.
WITH latest AS (
    SELECT DISTINCT ON (camis) camis, score, grade
    FROM inspection
    WHERE score IS NOT NULL
    ORDER BY camis, inspection_date DESC
)
SELECT CASE WHEN l.camis IS NULL THEN 'no outdoor dining'
            ELSE 'has outdoor dining' END AS segment,
       count(*)                            AS restaurants,
       round(avg(latest.score), 1)         AS avg_latest_score,
       round(100.0 * count(*) FILTER (WHERE latest.grade = 'A') / count(*), 1)
                                           AS pct_grade_a
FROM latest
LEFT JOIN (SELECT DISTINCT camis FROM restaurant_outdoor_link) l USING (camis)
GROUP BY segment;

-- Q7. Audit of the entity-resolution step (how were matches made?).
SELECT match_method, count(*) AS links, round(avg(similarity), 3) AS avg_similarity
FROM restaurant_outdoor_link
GROUP BY match_method;

-- Q8. Repeat offenders: restaurants whose LATEST score is worse than their
--     historical average (trend detection with a correlated subquery).
SELECT r.dba, r.boro, latest.score AS latest_score,
       round(hist.avg_score, 1)    AS historical_avg
FROM restaurant r
JOIN LATERAL (
    SELECT score FROM inspection i
    WHERE i.camis = r.camis AND score IS NOT NULL
    ORDER BY inspection_date DESC LIMIT 1
) latest ON TRUE
JOIN LATERAL (
    SELECT avg(score) AS avg_score FROM inspection i
    WHERE i.camis = r.camis AND score IS NOT NULL
) hist ON TRUE
WHERE latest.score > hist.avg_score + 10
ORDER BY latest.score - hist.avg_score DESC
LIMIT 10;

-- Q9. Find restaurants by criteria: each restaurant's CURRENT grade is the
--     grade of its latest graded inspection (DISTINCT ON). In the app the
--     WHERE clause is assembled dynamically from only the filters the user
--     supplied (street ILIKE, boro, cuisine ILIKE, grade, max score), all
--     passed as bind parameters. Example shown: street=BROADWAY + grade=A.
WITH latest AS (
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
WHERE r.street ILIKE '%' || 'BROADWAY' || '%'
  AND l.grade = 'A'
ORDER BY l.score ASC NULLS LAST, r.dba
LIMIT 20;
