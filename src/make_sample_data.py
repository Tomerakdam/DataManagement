"""
Generate realistic SAMPLE data in exactly the format of the two NYC OpenData
sources, including the real-world data-quality problems the ETL must handle:

  * source 1 is denormalized (restaurant fields repeated per violation row)
  * exact duplicate rows
  * missing scores / grades / phones / coordinates
  * inconsistent casing & whitespace in names
  * outdoor-dining names that only fuzzily match ("JOE'S PIZZA" vs "Joes Pizza LLC")

Used for demo / grading without waiting for the full 250K-row download.
Replace with real data via:  python src/download_data.py
"""
import csv
import os
import random

random.seed(42)
RAW = os.path.join(os.path.dirname(__file__), "..", "data", "raw")
os.makedirs(RAW, exist_ok=True)

BOROS = ["Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island"]
CUISINES = ["Pizza", "American", "Chinese", "Coffee/Tea", "Mexican", "Italian",
            "Japanese", "Bakery Products/Desserts", "Middle Eastern", "Thai",
            "Caribbean", "Korean", "Mediterranean", "Hamburgers", "Jewish/Kosher"]
STREETS = ["BROADWAY", "5 AVENUE", "BEDFORD AVENUE", "ROOSEVELT AVENUE",
           "GRAND CONCOURSE", "VICTORY BOULEVARD", "ATLANTIC AVENUE",
           "STEINWAY STREET", "MOTT STREET", "SMITH STREET", "KINGS HIGHWAY",
           "NORTHERN BOULEVARD", "AMSTERDAM AVENUE", "FLATBUSH AVENUE"]
NAME_A = ["JOE'S", "GOLDEN", "LITTLE", "BROOKLYN", "QUEENS", "EMPIRE", "LUCKY",
          "MAMA'S", "GREEN", "ROYAL", "SUNSET", "HARLEM", "VILLAGE", "CORNER",
          "HAPPY", "BLUE SKY", "OLD CITY", "SILVER", "TASTY", "URBAN"]
NAME_B = ["PIZZA", "DINER", "GARDEN", "KITCHEN", "GRILL", "CAFE", "DELI",
          "NOODLE HOUSE", "TAQUERIA", "BAKERY", "BISTRO", "BBQ", "SUSHI",
          "FALAFEL", "BURGER BAR", "RAMEN", "CANTINA", "TRATTORIA"]

VIOLATIONS = [
    ("02B", "Hot food item not held at or above 140 F.", True),
    ("02G", "Cold food item held above 41 F.", True),
    ("04L", "Evidence of mice or live mice present in facility's food and/or non-food areas.", True),
    ("04M", "Live roaches present in facility's food and/or non-food areas.", True),
    ("04N", "Filth flies or food/refuse/sewage-associated flies present.", True),
    ("06C", "Food not protected from potential source of contamination.", True),
    ("06D", "Food contact surface not properly washed, rinsed and sanitized.", True),
    ("08A", "Facility not vermin proof. Harborage or conditions conducive to attracting vermin.", False),
    ("09C", "Food contact surface not properly maintained.", False),
    ("10B", "Plumbing not properly installed or maintained.", False),
    ("10F", "Non-food contact surface improperly constructed or maintained.", False),
    ("16B", "The original nutritional fact labels/information not conspicuously posted.", False),
]

INSPECTION_TYPES = ["Cycle Inspection / Initial Inspection",
                    "Cycle Inspection / Re-inspection",
                    "Pre-permit (Operational) / Initial Inspection"]
ACTIONS = ["Violations were cited in the following area(s).",
           "No violations were recorded at the time of this inspection.",
           "Establishment Closed by DOHMH."]

def rand_date(y0=2023, y1=2026):
    y = random.randint(y0, y1)
    m = random.randint(1, 12)
    d = random.randint(1, 28)
    return f"{y:04d}-{m:02d}-{d:02d}T00:00:00.000"

def grade_for(score):
    if score is None: return ""
    if score <= 13: return "A"
    if score <= 27: return "B"
    return "C"

# ---------------- restaurants ----------------
restaurants = []
used = set()
camis = 41000000
while len(restaurants) < 320:
    name = f"{random.choice(NAME_A)} {random.choice(NAME_B)}"
    if name in used:
        continue
    used.add(name)
    camis += random.randint(1, 9)
    boro = random.choice(BOROS)
    restaurants.append({
        "camis": camis,
        "dba": name,
        "boro": boro,
        "building": str(random.randint(1, 2500)),
        "street": random.choice(STREETS),
        "zipcode": f"1{random.randint(0,1)}{random.randint(0,4)}{random.randint(10,99)}",
        "phone": f"{random.choice(['212','718','917','347'])}{random.randint(1000000,9999999)}",
        "cuisine_description": random.choice(CUISINES),
        "latitude": round(random.uniform(40.55, 40.90), 6),
        "longitude": round(random.uniform(-74.15, -73.75), 6),
    })

# ---------------- source 1: inspections (denormalized) ----------------
rows = []
for r in restaurants:
    for _ in range(random.randint(1, 5)):           # inspections per restaurant
        date = rand_date()
        itype = random.choice(INSPECTION_TYPES)
        if random.random() < 0.08:                   # missing score (real quirk)
            score, grade, action = None, "", ACTIONS[1]
        else:
            score = max(0, int(random.gauss(16, 10)))
            grade = grade_for(score) if random.random() > 0.25 else ""  # ungraded inspections
            action = ACTIONS[0]
        n_viol = 0 if score in (None, 0) else random.randint(1, 4)
        viols = random.sample(VIOLATIONS, n_viol) if n_viol else [("", "", None)]
        for code, desc, crit in viols:
            row = {
                "camis": r["camis"],
                # dirty casing / whitespace on purpose:
                "dba": (r["dba"].title() if random.random() < 0.15 else r["dba"]) +
                       ("  " if random.random() < 0.05 else ""),
                "boro": r["boro"],
                "building": r["building"],
                "street": r["street"],
                "zipcode": r["zipcode"] if random.random() > 0.03 else "",
                "phone": r["phone"] if random.random() > 0.05 else "",
                "cuisine_description": r["cuisine_description"],
                "inspection_date": date,
                "action": action,
                "violation_code": code,
                "violation_description": desc,
                "critical_flag": ("Critical" if crit else "Not Critical") if code else "Not Applicable",
                "score": "" if score is None else str(score),
                "grade": grade,
                "grade_date": date if grade else "",
                "record_date": "2026-06-30T00:00:00.000",
                "inspection_type": itype,
                "latitude": r["latitude"] if random.random() > 0.04 else "",
                "longitude": r["longitude"] if random.random() > 0.04 else "",
            }
            rows.append(row)
            if random.random() < 0.03:               # exact duplicate rows (real quirk)
                rows.append(dict(row))

random.shuffle(rows)
with open(os.path.join(RAW, "inspections.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)

# ---------------- source 2: open restaurant applications ----------------
def mangle(name: str) -> str:
    """Simulate how the same restaurant is spelled differently in source 2."""
    out = name
    style = random.random()
    if style < 0.35:   out = name.title()
    elif style < 0.5:  out = name.replace("'", "")
    if random.random() < 0.4:
        out += random.choice([" LLC", " INC", " CORP", " NYC"])
    return out

apps = []
oid = 5000
linked = random.sample(restaurants, 140)             # 140 truly have outdoor dining
for r in linked:
    oid += random.randint(1, 7)
    interest = random.choice(["sidewalk", "roadway", "both", "both"])
    apps.append({
        "objectid": oid,
        "restaurant_name": mangle(r["dba"]),
        "legal_business_name": mangle(r["dba"]) + " LLC",
        "bulding_number": r["building"],             # field really is misspelled at source
        "street": r["street"].title() if random.random() < 0.5 else r["street"],
        "borough": r["boro"],
        "zip": r["zipcode"],
        "seating_interest_sidewalk": interest,
        "approved_for_sidewalk_seating": "yes" if interest in ("sidewalk", "both") else "no",
        "approved_for_roadway_seating": "yes" if interest in ("roadway", "both") else "no",
        "qualify_alcohol": random.choice(["yes", "no"]),
        "sidewalk_dimensions_area": str(random.randint(40, 400)) if interest in ("sidewalk", "both") else "",
        "roadway_dimensions_area": str(random.randint(40, 300)) if interest in ("roadway", "both") else "",
        "time_of_submission": rand_date(2020, 2021),
    })
for _ in range(40):                                   # apps with no match in source 1
    oid += random.randint(1, 7)
    apps.append({
        "objectid": oid,
        "restaurant_name": f"{random.choice(NAME_A)} {random.choice(NAME_B)} #{random.randint(2,9)}",
        "legal_business_name": "",
        "bulding_number": str(random.randint(1, 2500)),
        "street": random.choice(STREETS),
        "borough": random.choice(BOROS),
        "zip": f"1{random.randint(0,1)}{random.randint(0,4)}{random.randint(10,99)}",
        "seating_interest_sidewalk": random.choice(["sidewalk", "roadway", "both"]),
        "approved_for_sidewalk_seating": random.choice(["yes", "no"]),
        "approved_for_roadway_seating": random.choice(["yes", "no"]),
        "qualify_alcohol": random.choice(["yes", "no"]),
        "sidewalk_dimensions_area": "",
        "roadway_dimensions_area": "",
        "time_of_submission": rand_date(2020, 2021),
    })

random.shuffle(apps)
with open(os.path.join(RAW, "open_restaurants.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(apps[0].keys()))
    w.writeheader()
    w.writerows(apps)

print(f"sample inspections rows:      {len(rows)}")
print(f"sample outdoor applications:  {len(apps)}")
