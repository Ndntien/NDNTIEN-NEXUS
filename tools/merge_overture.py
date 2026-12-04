#!/usr/bin/env python3
"""Gộp CSV Overture vào nexus_core.db (giữ nguyên schema, rtree, fts).
Dùng: python merge_overture.py <base.db> <overture.csv> <out.db>
- Điểm mới có osm_type='ovt', osm_id = hash ổn định của id Overture.
- Bỏ điểm trùng (cùng tên chuẩn hoá, cách nhau < ~65m) với điểm đã có.
- Category Overture lạ thì bỏ, in ra top để mày bổ sung vào MAP/RULES."""
import sys, csv, shutil, sqlite3, unicodedata, re, hashlib, collections

base, src, out = sys.argv[1:4]
CELL = 0.0006  # ~65 m

# (từ khoá trong category Overture) -> (category, subtype) đã có sẵn trong DB. Khớp từ trên xuống.
RULES = [
    ("fast_food", ("amenity", "fast_food")),
    ("coffee", ("amenity", "cafe")), ("cafe", ("amenity", "cafe")), ("tea_", ("amenity", "cafe")),
    ("karaoke", ("amenity", "karaoke_box")),
    ("pub", ("amenity", "pub")), ("bar", ("amenity", "bar")), ("nightclub", ("amenity", "bar")),
    ("restaurant", ("amenity", "restaurant")), ("eatery", ("amenity", "restaurant")),
    ("food_court", ("amenity", "restaurant")), ("diner", ("amenity", "restaurant")),
    ("bakery", ("shop", "bakery")),
    ("pharmacy", ("amenity", "pharmacy")), ("drugstore", ("amenity", "pharmacy")),
    ("hospital", ("amenity", "hospital")),
    ("dentist", ("amenity", "dentist")), ("dental", ("amenity", "dentist")),
    ("clinic", ("amenity", "clinic")), ("medical_center", ("amenity", "clinic")),
    ("doctor", ("amenity", "doctors")), ("physician", ("amenity", "doctors")),
    ("gas_station", ("amenity", "fuel")), ("fuel", ("amenity", "fuel")),
    ("ev_charging", ("amenity", "charging_station")),
    ("atm", ("amenity", "atm")), ("bank", ("amenity", "bank")), ("credit_union", ("amenity", "bank")),
    ("supermarket", ("shop", "supermarket")), ("grocery", ("shop", "convenience")),
    ("convenience", ("shop", "convenience")), ("market", ("amenity", "marketplace")),
    ("department_store", ("shop", "department_store")),
    ("hostel", ("tourism", "hostel")), ("motel", ("tourism", "motel")),
    ("bed_and_breakfast", ("tourism", "guest_house")), ("guest_house", ("tourism", "guest_house")),
    ("homestay", ("tourism", "guest_house")), ("hotel", ("tourism", "hotel")), ("resort", ("tourism", "hotel")),
    ("kindergarten", ("amenity", "kindergarten")), ("preschool", ("amenity", "kindergarten")),
    ("day_care", ("amenity", "kindergarten")),
    ("university", ("amenity", "university")), ("college", ("amenity", "college")),
    ("school", ("amenity", "school")),
    ("hair", ("shop", "hairdresser")), ("barber", ("shop", "hairdresser")),
    ("massage", ("shop", "massage")), ("spa", ("shop", "massage")),
    ("beauty", ("shop", "beauty")), ("nail", ("shop", "beauty")),
    ("motorcycle_repair", ("shop", "motorcycle_repair")), ("motorcycle", ("shop", "motorcycle")),
    ("car_repair", ("shop", "car_repair")), ("auto_repair", ("shop", "car_repair")),
    ("mechanic", ("shop", "car_repair")), ("car_dealer", ("shop", "car")),
    ("clothing", ("shop", "clothes")), ("fashion", ("shop", "clothes")),
    ("mobile_phone", ("shop", "mobile_phone")), ("electronics", ("shop", "electronics")),
    ("computer", ("shop", "electronics")), ("jewelry", ("shop", "jewelry")),
    ("furniture", ("shop", "furniture")), ("book", ("shop", "books")),
    ("hardware", ("shop", "hardware")), ("pet", ("shop", "pet")), ("optical", ("shop", "optician")),
    ("optician", ("shop", "optician")),
    ("place_of_worship", ("amenity", "place_of_worship")), ("church", ("amenity", "place_of_worship")),
    ("temple", ("amenity", "place_of_worship")), ("pagoda", ("amenity", "place_of_worship")),
    ("mosque", ("amenity", "place_of_worship")), ("buddhist", ("amenity", "place_of_worship")),
    ("park", ("leisure", "park")), ("garden", ("leisure", "garden")),
    ("gym", ("leisure", "fitness_centre")), ("fitness", ("leisure", "fitness_centre")),
    ("sports_club", ("leisure", "sports_centre")), ("stadium", ("leisure", "sports_centre")),
    ("cinema", ("amenity", "cinema")), ("movie_theater", ("amenity", "cinema")),
    ("museum", ("tourism", "museum")), ("landmark", ("tourism", "attraction")),
    ("tourist_attraction", ("tourism", "attraction")),
    ("police", ("amenity", "police")), ("post_office", ("amenity", "post_office")),
    ("government", ("office", "government")), ("city_hall", ("office", "government")),
    ("courthouse", ("office", "government")),
    ("bus_station", ("amenity", "bus_station")), ("parking", ("amenity", "parking")),
]

def norm(s):
    s = unicodedata.normalize("NFKD", s.replace("đ", "d").replace("Đ", "D"))
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    return re.sub(r"[^a-z0-9]+", "", s)

def mapcat(c):
    c = c.lower()
    for kw, pair in RULES:
        if kw in c:
            return pair
    return None

shutil.copyfile(base, out)
db = sqlite3.connect(out)
cur = db.cursor()

grid = set()
def cell(lat, lon): return (int(lat / CELL), int(lon / CELL))
def seen(n, lat, lon):
    cy, cx = cell(lat, lon)
    return any((n, cy + dy, cx + dx) in grid for dy in (-1, 0, 1) for dx in (-1, 0, 1))
def remember(n, lat, lon):
    cy, cx = cell(lat, lon); grid.add((n, cy, cx))

for name, lat, lon in cur.execute("SELECT name, latitude, longitude FROM poi WHERE name != ''"):
    n = norm(name)
    if n: remember(n, lat, lon)

next_id = cur.execute("SELECT max(id) FROM poi").fetchone()[0] + 1
known_pairs = set(cur.execute("SELECT DISTINCT category, subtype FROM poi"))
added = dup = unmapped_n = bad = 0
unmapped = collections.Counter()

with open(src, newline="", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        try:
            lat, lon = float(row["lat"]), float(row["lon"])
        except ValueError:
            bad += 1; continue
        name = (row["name"] or "").strip()
        n = norm(name)
        if not n:
            bad += 1; continue
        pair = mapcat(row["cat"] or "")
        if not pair:
            unmapped[row["cat"]] += 1; unmapped_n += 1; continue
        if seen(n, lat, lon):
            dup += 1; continue
        oid = int(hashlib.sha1(row["id"].encode()).hexdigest()[:15], 16)
        addr = (row.get("address") or "").strip()
        cur.execute("INSERT OR IGNORE INTO poi(id,osm_type,osm_id,name,category,subtype,latitude,longitude,address)"
                    " VALUES(?,?,?,?,?,?,?,?,?)", (next_id, "ovt", oid, name, pair[0], pair[1], lat, lon, addr))
        if cur.rowcount == 0:
            dup += 1; continue
        cur.execute("INSERT INTO poi_rtree(id,min_lon,max_lon,min_lat,max_lat) VALUES(?,?,?,?,?)",
                    (next_id, lon, lon, lat, lat))
        cur.execute("INSERT INTO poi_fts(rowid,name,address,category,subtype) VALUES(?,?,?,?,?)",
                    (next_id, name, addr, pair[0], pair[1]))
        remember(n, lat, lon)
        next_id += 1; added += 1

db.commit()
cur.execute("INSERT INTO poi_fts(poi_fts) VALUES('optimize')")
cur.execute("ANALYZE"); db.commit()
db.execute("VACUUM"); db.close()

print(f"thêm {added} | trùng OSM/lặp {dup} | category lạ bị bỏ {unmapped_n} | dòng lỗi {bad}")
print("pair mới chưa có trong DB cũ:", sorted({mapcat(k) for k in unmapped} - {None}) if False else "(không có, mapping chỉ dùng pair đã có)")
print("top category lạ (bổ sung vào RULES nếu muốn):")
for c, k in unmapped.most_common(25): print(f"  {k:7d}  {c}")
