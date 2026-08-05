
CREATE EXTENSION IF NOT EXISTS pg_trgm;  -- trigram similarity for fuzzy name matching

DROP TABLE IF EXISTS restaurant_outdoor_link CASCADE;
DROP TABLE IF EXISTS inspection_violation   CASCADE;
DROP TABLE IF EXISTS inspection             CASCADE;
DROP TABLE IF EXISTS outdoor_application    CASCADE;
DROP TABLE IF EXISTS restaurant             CASCADE;
DROP TABLE IF EXISTS violation_code         CASCADE;
DROP TABLE IF EXISTS cuisine                CASCADE;


CREATE TABLE cuisine (
    cuisine_id   SERIAL PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE
);

CREATE TABLE restaurant (
    camis        BIGINT PRIMARY KEY,
    dba          TEXT NOT NULL,                -- "doing business as" (public name)
    boro         TEXT NOT NULL CHECK (boro IN
                   ('Manhattan','Brooklyn','Queens','Bronx','Staten Island','Unknown')),
    building     TEXT,
    street       TEXT,
    zipcode      CHAR(5),
    phone        CHAR(10),
    cuisine_id   INT REFERENCES cuisine(cuisine_id),
    latitude     NUMERIC(9,6) CHECK (latitude  BETWEEN 40.4 AND 41.0 OR latitude  IS NULL),
    longitude    NUMERIC(9,6) CHECK (longitude BETWEEN -74.3 AND -73.6 OR longitude IS NULL)
);

-- One row per inspection EVENT (the source repeats it per violation).
CREATE TABLE inspection (
    inspection_id   SERIAL PRIMARY KEY,
    camis           BIGINT NOT NULL REFERENCES restaurant(camis) ON DELETE CASCADE,
    inspection_date DATE   NOT NULL,
    inspection_type TEXT,
    action          TEXT,
    score           INT CHECK (score >= 0),    -- NULL = not scored (documented missing value)
    grade           CHAR(1) CHECK (grade IN ('A','B','C','P','Z','N')),
    grade_date      DATE,
    UNIQUE (camis, inspection_date, inspection_type)   -- dedup guarantee
);

CREATE TABLE violation_code (
    code         VARCHAR(8) PRIMARY KEY,
    description  TEXT NOT NULL,
    critical     BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE inspection_violation (
    inspection_id  INT NOT NULL REFERENCES inspection(inspection_id) ON DELETE CASCADE,
    code           VARCHAR(8) NOT NULL REFERENCES violation_code(code),
    PRIMARY KEY (inspection_id, code)
);

CREATE TABLE outdoor_application (
    app_id               BIGINT PRIMARY KEY,      -- objectid from source
    restaurant_name      TEXT NOT NULL,
    legal_business_name  TEXT,
    building             TEXT,
    street               TEXT,
    borough              TEXT,
    zipcode              CHAR(5),
    seating_interest     TEXT CHECK (seating_interest IN
                            ('sidewalk','roadway','both','openstreets')),
    approved_sidewalk    BOOLEAN,
    approved_roadway     BOOLEAN,
    qualify_alcohol      BOOLEAN,
    sidewalk_area_sqft   NUMERIC(10,2) CHECK (sidewalk_area_sqft >= 0),
    roadway_area_sqft    NUMERIC(10,2) CHECK (roadway_area_sqft  >= 0),
    submitted_at         TIMESTAMP
);

CREATE TABLE restaurant_outdoor_link (
    camis        BIGINT NOT NULL REFERENCES restaurant(camis)          ON DELETE CASCADE,
    app_id       BIGINT NOT NULL REFERENCES outdoor_application(app_id) ON DELETE CASCADE,
    match_method TEXT   NOT NULL CHECK (match_method IN ('exact_address','fuzzy_name')),
    similarity   NUMERIC(4,3) CHECK (similarity BETWEEN 0 AND 1),
    PRIMARY KEY (camis, app_id)
);

CREATE INDEX idx_restaurant_dba_trgm ON restaurant USING gin (dba gin_trgm_ops); -- fuzzy search
CREATE INDEX idx_restaurant_boro     ON restaurant (boro);
CREATE INDEX idx_restaurant_cuisine  ON restaurant (cuisine_id);
CREATE INDEX idx_inspection_camis    ON inspection (camis, inspection_date DESC);
CREATE INDEX idx_inspection_grade    ON inspection (grade) WHERE grade IS NOT NULL;
CREATE INDEX idx_iv_code             ON inspection_violation (code);
CREATE INDEX idx_outdoor_name_trgm   ON outdoor_application USING gin (restaurant_name gin_trgm_ops);
CREATE INDEX idx_outdoor_zip         ON outdoor_application (zipcode);
