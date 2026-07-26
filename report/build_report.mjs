import {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType,
  Table, TableRow, TableCell, WidthType, ShadingType, BorderStyle,
  ImageRun, LevelFormat, convertInchesToTwip,
} from "docx";
import * as fs from "fs";

const MONO = "Consolas";
const code = (t) => new Paragraph({
  shading: { type: ShadingType.CLEAR, fill: "F2F2F2" },
  spacing: { before: 40, after: 40 },
  indent: { left: 240 },
  children: [new TextRun({ text: t, font: MONO, size: 17 })],
});
const p = (t, opts = {}) => new Paragraph({
  spacing: { after: 120 }, alignment: AlignmentType.JUSTIFIED,
  children: [new TextRun({ text: t, size: 21 })], ...opts,
});
const runs = (parts) => new Paragraph({
  spacing: { after: 120 }, alignment: AlignmentType.JUSTIFIED,
  children: parts.map(([t, o]) => new TextRun({ text: t, size: 21, ...o })),
});
const h1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, spacing: { before: 240, after: 120 }, children: [new TextRun(t)] });
const h2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, spacing: { before: 160, after: 80 }, children: [new TextRun(t)] });
const bullet = (t) => new Paragraph({
  numbering: { reference: "bul", level: 0 }, spacing: { after: 60 },
  alignment: AlignmentType.JUSTIFIED,
  children: [new TextRun({ text: t, size: 21 })],
});

const cell = (t, { header = false, w } = {}) => new TableCell({
  width: { size: w, type: WidthType.DXA },
  shading: header ? { type: ShadingType.CLEAR, fill: "2C5F8A" } : undefined,
  margins: { top: 60, bottom: 60, left: 100, right: 100 },
  children: [new Paragraph({
    children: [new TextRun({ text: t, size: 19, bold: header, color: header ? "FFFFFF" : "000000" })],
  })],
});

const srcTable = new Table({
  columnWidths: [3600, 2100, 1700, 2000],
  width: { size: 9400, type: WidthType.DXA },
  borders: Object.fromEntries(["top","bottom","left","right","insideHorizontal","insideVertical"]
    .map(k => [k, { style: BorderStyle.SINGLE, size: 4, color: "999999" }])),
  rows: [
    new TableRow({ children: [
      cell("Dataset", { header: true, w: 3600 }), cell("Portal ID", { header: true, w: 2100 }),
      cell("Size", { header: true, w: 1700 }), cell("Granularity", { header: true, w: 2000 }) ]}),
    new TableRow({ children: [
      cell("DOHMH NYC Restaurant Inspection Results", { w: 3600 }), cell("43nn-pn8j", { w: 2100 }),
      cell("~250K rows", { w: 1700 }), cell("one row per (inspection, violation)", { w: 2000 }) ]}),
    new TableRow({ children: [
      cell("Open Restaurant Applications (outdoor dining)", { w: 3600 }), cell("pitm-atqc", { w: 2100 }),
      cell("~13K rows", { w: 1700 }), cell("one row per application", { w: 2000 }) ]}),
  ],
});

const doc = new Document({
  numbering: { config: [{ reference: "bul", levels: [{
    level: 0, format: LevelFormat.BULLET, text: "\u2022",
    style: { paragraph: { indent: { left: convertInchesToTwip(0.3), hanging: convertInchesToTwip(0.15) } } },
  }]}]},
  styles: { default: { document: { run: { font: "Calibri", size: 21 } } } },
  sections: [{
    properties: { page: { margin: { top: 1080, bottom: 1080, left: 1180, right: 1180 } } },
    children: [
      new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 60 },
        children: [new TextRun({ text: "NYC Food Safety & Outdoor Dining Explorer", bold: true, size: 34 })] }),
      new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 },
        children: [new TextRun({ text: "Data Management — Course Project (2026b)  |  Team: <names & IDs here>", size: 20, italics: true })] }),

      h1("1. Application Overview"),
      p("Our application integrates two public NYC OpenData sources into a single normalized PostgreSQL database and lets a user explore the hygiene record of New York City restaurants: search a restaurant by (possibly misspelled) name, view its full inspection and violation history, rank the worst establishments per borough, compare grade distributions across cuisines, and — using the integrated second source — ask whether restaurants with approved outdoor dining are cleaner or dirtier than those without. The user-facing part is a deliberately simple command-line menu (7 features), since the emphasis of the project is data management: each menu option executes a non-trivial SQL query over the normalized schema."),
      p("The pipeline is fully reproducible: download_data.py pulls both datasets through the Socrata SODA API, and etl.py rebuilds the entire database (staging, cleaning, normalization, deduplication and cross-source entity resolution) in a single transaction."),

      h1("2. Data Sources"),
      srcTable,
      new Paragraph({ spacing: { before: 120 }, children: [] }),
      runs([["Source 1 — DOHMH Restaurant Inspection Results. ", { bold: true }],
        ["Every health inspection of every NYC food establishment: restaurant identity (CAMIS id, name, address, cuisine), inspection event (date, type, action, score, grade) and the individual violations cited (code, description, critical flag). The file is heavily denormalized: a single inspection that cited four violations appears as four rows, each repeating all restaurant and inspection attributes. Scoring convention: a higher score is worse; score \u226413 maps to grade A, 14\u201327 to B, \u226528 to C.", {}]]),
      runs([["Source 2 — Open Restaurant Applications. ", { bold: true }],
        ["Applications submitted to the city's outdoor-dining program: restaurant and legal business name, address, requested seating type (sidewalk / roadway / both), approval flags, seating area and alcohol qualification. Crucially, this dataset does not contain the CAMIS identifier, so it cannot be joined to source 1 directly \u2014 which is exactly the integration challenge we chose to tackle.", {}]]),

      h1("3. Data Management Challenges"),
      h2("3.1 Integrating sources with no shared key (entity resolution)"),
      p("The same physical restaurant appears as \u201CJOE'S PIZZA\u201D in source 1 and \u201CJoes Pizza LLC\u201D in source 2, with no common identifier. We resolve entities in two passes. Pass 1 (exact): names are canonicalized \u2014 uppercased, punctuation stripped, legal suffixes (LLC / INC / CORP / NYC \u2026) removed \u2014 and matched together with an exact address match on (zipcode, building). Pass 2 (fuzzy): remaining applications are matched on (borough, building) \u2014 deliberately not zipcode, which is sometimes missing \u2014 using PostgreSQL's pg_trgm trigram similarity on the canonicalized names, accepting the best candidate with similarity \u2265 0.55."),
      p("Two design decisions matter here. First, matches are never merged into the data; they are recorded in a bridge table restaurant_outdoor_link(camis, app_id, match_method, similarity), so every integration decision is auditable, reversible and queryable (Q7). Second, we do not force-match: applications with no sufficiently similar candidate remain unmatched rather than polluting the database with wrong links. On our demo run the resolver produced 135 exact and 5 fuzzy links and correctly left 40 applications unmatched."),
      h2("3.2 Denormalized input \u2192 3NF"),
      p("Source 1 mixes three entities in one file. The ETL splits it into restaurant (one row per CAMIS), inspection (one row per inspection event) and a violation_code catalog connected through the M:N table inspection_violation. Restaurant attributes are taken from the most recent row per CAMIS (DISTINCT ON \u2026 ORDER BY inspection_date DESC), since establishments change names and cuisines over time."),
      h2("3.3 Duplicates"),
      p("The raw file contains exact duplicate rows, and each inspection event appears once per violation. Deduplication happens at two levels: SELECT DISTINCT when populating the M:N table, and a natural key (camis, inspection_date, inspection_type) enforced by a UNIQUE constraint when collapsing violation-level rows into inspection events \u2014 so the database itself guarantees the invariant, not only the ETL code."),
      h2("3.4 Missing and dirty values"),
      p("Roughly 8% of inspections carry no score and a quarter of them no grade (grades P/Z/N mean \u201Cpending\u201D). Empty strings, N/A markers, malformed zipcodes and phone numbers are converted to NULL by validation regexes; boroughs are canonicalized; names are case- and whitespace-normalized. We deliberately never impute grades or scores \u2014 analytical queries exclude NULLs explicitly (e.g. WHERE score IS NOT NULL) and a data-quality dashboard in the app reports missingness honestly. CHECK constraints (score \u2265 0, grade \u2208 {A,B,C,P,Z,N}, coordinates inside the NYC bounding box) reject dirty values that survive cleaning."),
      p("The constraints proved their worth on first contact with the real data: the source encodes missing coordinates as (0.0, 0.0) \u2014 a point in the Atlantic Ocean \u2014 rather than as empty fields. Our first ETL run over the full dataset failed because the bounding-box CHECK constraint on restaurant coordinates rejected such a row. Instead of loosening the constraint, we extended the cleaning step to map out-of-range coordinates to NULL, consistent with our policy for other disguised missing values. This is a concrete example of database-enforced integrity catching a data-quality problem that a purely application-side pipeline would have loaded silently."),

      h1("4. Database Design"),
      p("The schema has five entity tables and two relationship tables (M:N junction + integration bridge). CAMIS is the natural primary key of restaurant; inspections get a surrogate key plus the UNIQUE natural key described above; cuisine is factored into a small dimension to avoid repeating free-text cuisine names on 27K restaurants."),
      new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 80, after: 80 },
        children: [new ImageRun({ type: "png", data: fs.readFileSync("er_diagram.png"),
          transformation: { width: 620, height: 300 } })] }),
      new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 160 },
        children: [new TextRun({ text: "Figure 1: schema diagram (underlined = primary key, italic = foreign key).", size: 18, italics: true })] }),
      bullet("Integrity: all FKs declared with ON DELETE CASCADE where the child is meaningless without the parent; CHECK constraints on grades, scores, boroughs, seating types and coordinates; UNIQUE on cuisine names and on the inspection natural key."),
      bullet("Indexes: B-tree on inspection(camis, inspection_date DESC) for history lookups, on restaurant(boro) and (cuisine_id) for the aggregation queries, and a partial index on inspection(grade) WHERE grade IS NOT NULL. Two GIN trigram indexes (restaurant.dba, outdoor_application.restaurant_name) accelerate both the fuzzy user search and the entity-resolution join."),
      bullet("The bridge table restaurant_outdoor_link stores match provenance (method, similarity), making the integration step itself a first-class, queryable part of the schema."),

      h1("5. Representative SQL Queries"),
      p("The full commented set is in sql/queries.sql; all are runnable from the application. Three highlights:"),
      runs([["Q1 \u2014 typo-tolerant search ", { bold: true }], ["(pg_trgm similarity operator, backed by the GIN index):", {}]]),
      code("SELECT camis, dba, boro, round(similarity(dba, upper('joes piza'))::NUMERIC, 2) AS sim"),
      code("FROM restaurant WHERE dba % upper('joes piza') ORDER BY sim DESC LIMIT 15;"),
      runs([["Q6 \u2014 cross-source integration ", { bold: true }], ["(does approved outdoor dining correlate with hygiene?):", {}]]),
      code("WITH latest AS (SELECT DISTINCT ON (camis) camis, score, grade FROM inspection"),
      code("                WHERE score IS NOT NULL ORDER BY camis, inspection_date DESC)"),
      code("SELECT CASE WHEN l.camis IS NULL THEN 'no outdoor dining' ELSE 'has outdoor dining' END AS segment,"),
      code("       count(*) AS restaurants, round(avg(latest.score),1) AS avg_latest_score,"),
      code("       round(100.0*count(*) FILTER (WHERE latest.grade='A')/count(*),1) AS pct_grade_a"),
      code("FROM latest LEFT JOIN (SELECT DISTINCT camis FROM restaurant_outdoor_link) l USING (camis)"),
      code("GROUP BY segment;"),
      runs([["Q8 \u2014 repeat offenders ", { bold: true }], ["(restaurants whose latest score is \u226510 points worse than their historical average; LATERAL correlated subqueries):", {}]]),
      code("SELECT r.dba, r.boro, latest.score, round(hist.avg_score,1) AS historical_avg"),
      code("FROM restaurant r"),
      code("JOIN LATERAL (SELECT score FROM inspection i WHERE i.camis=r.camis AND score IS NOT NULL"),
      code("              ORDER BY inspection_date DESC LIMIT 1) latest ON TRUE"),
      code("JOIN LATERAL (SELECT avg(score) AS avg_score FROM inspection i"),
      code("              WHERE i.camis=r.camis AND score IS NOT NULL) hist ON TRUE"),
      code("WHERE latest.score > hist.avg_score + 10 ORDER BY latest.score-hist.avg_score DESC;"),
      p("Other queries demonstrate FILTER-based pivoting (grade distribution per cuisine, Q4), HAVING with minimum-support thresholds (Q3), aggregation over the M:N violation table (Q5) and auditing of the entity-resolution output (Q7)."),
    ],
  }],
});

Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync("NYC_Food_Safety_Report.docx", buf);
  console.log("report written");
});
