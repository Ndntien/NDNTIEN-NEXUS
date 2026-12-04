#!/usr/bin/env python3
"""Gộp nhiều nguồn POI (CSV) vào nexus_core.db, giữ nguyên schema/rtree/fts.
Dùng: python merge_pois.py <base.db> <out.db> <tag>:<file.csv> [<tag>:<file.csv> ...]
  tag ví dụ: osm | ovt | fsq   (gộp theo thứ tự đưa vào; nguồn đưa trước thắng khi trùng)
CSV cần cột: id,name,lon,lat  + (cat  HOẶC  category,subtype)  + address (tuỳ chọn)
  - có 'category','subtype' -> dùng thẳng (nguồn OSM)
  - chỉ có 'cat' -> map qua RULES bên dưới (Overture/Foursquare)
  - có 'osm_type','osm_id' -> dùng đúng giá trị đó, không thì dùng tag + hash của id
Bỏ điểm trùng (cùng tên chuẩn hoá, cách < ~65m) với điểm đã có."""
import sys, csv, shutil, sqlite3, unicodedata, re, hashlib, collections

CELL = 0.0006  # ~65 m

# (cụm từ khoá, (category, subtype)). Khớp theo TỪ trong tên category (tách bằng _), từ trên xuống dưới.
RULES = [
    ("fast_food", ("amenity", "fast_food")), ("street_food", ("amenity", "fast_food")),
    ("food_stand", ("amenity", "fast_food")), ("food_stall", ("amenity", "fast_food")),
    ("food_truck", ("amenity", "fast_food")), ("snack", ("amenity", "fast_food")),
    ("burger", ("amenity", "fast_food")), ("sandwich", ("amenity", "fast_food")),
    ("banh_mi", ("amenity", "fast_food")), ("pizza", ("amenity", "fast_food")),
    ("ice_cream", ("amenity", "ice_cream")), ("dessert", ("amenity", "ice_cream")),
    ("frozen_yogurt", ("amenity", "ice_cream")),
    ("bubble_tea", ("amenity", "cafe")), ("boba", ("amenity", "cafe")), ("juice", ("amenity", "cafe")),
    ("smoothie", ("amenity", "cafe")), ("coffee", ("amenity", "cafe")), ("cafe", ("amenity", "cafe")),
    ("tea", ("amenity", "cafe")),
    ("karaoke", ("amenity", "karaoke_box")), ("nightclub", ("amenity", "nightclub")),
    ("biergarten", ("amenity", "biergarten")), ("beer_garden", ("amenity", "biergarten")),
    ("barber", ("shop", "hairdresser")), ("hair", ("shop", "hairdresser")),
    ("pub", ("amenity", "pub")), ("brewery", ("amenity", "pub")), ("bar", ("amenity", "bar")),
    ("lounge", ("amenity", "bar")), ("wine", ("amenity", "bar")), ("beer", ("amenity", "pub")),
    ("food_court", ("amenity", "food_court")),
    ("restaurant", ("amenity", "restaurant")), ("eatery", ("amenity", "restaurant")),
    ("diner", ("amenity", "restaurant")), ("noodle", ("amenity", "restaurant")),
    ("pho", ("amenity", "restaurant")), ("hot_pot", ("amenity", "restaurant")),
    ("seafood", ("amenity", "restaurant")), ("bbq", ("amenity", "restaurant")),
    ("barbecue", ("amenity", "restaurant")), ("grill", ("amenity", "restaurant")),
    ("sushi", ("amenity", "restaurant")), ("steakhouse", ("amenity", "restaurant")),
    ("buffet", ("amenity", "restaurant")), ("vegetarian", ("amenity", "restaurant")),
    ("vegan", ("amenity", "restaurant")), ("bistro", ("amenity", "restaurant")),
    ("dim_sum", ("amenity", "restaurant")), ("dumpling", ("amenity", "restaurant")),
    ("bakery", ("shop", "bakery")), ("pastry", ("shop", "pastry")),
    ("pharmacy", ("amenity", "pharmacy")), ("drugstore", ("amenity", "pharmacy")),
    ("hospital", ("amenity", "hospital")),
    ("dentist", ("amenity", "dentist")), ("dental", ("amenity", "dentist")),
    ("clinic", ("amenity", "clinic")), ("medical_center", ("amenity", "clinic")),
    ("doctor", ("amenity", "doctors")), ("physician", ("amenity", "doctors")),
    ("gas_station", ("amenity", "fuel")), ("fuel", ("amenity", "fuel")), ("petrol", ("amenity", "fuel")),
    ("ev_charging", ("amenity", "charging_station")), ("charging_station", ("amenity", "charging_station")),
    ("atm", ("amenity", "atm")), ("bank", ("amenity", "bank")), ("credit_union", ("amenity", "bank")),
    ("supermarket", ("shop", "supermarket")), ("grocery", ("shop", "convenience")),
    ("convenience", ("shop", "convenience")), ("kiosk", ("shop", "kiosk")),
    ("market", ("amenity", "marketplace")), ("department_store", ("shop", "department_store")),
    ("florist", ("shop", "florist")), ("gift", ("shop", "gift")), ("laundry", ("shop", "laundry")),
    ("hostel", ("tourism", "hostel")), ("motel", ("tourism", "motel")),
    ("bed_and_breakfast", ("tourism", "guest_house")), ("guest_house", ("tourism", "guest_house")),
    ("homestay", ("tourism", "guest_house")), ("hotel", ("tourism", "hotel")), ("resort", ("tourism", "hotel")),
    ("kindergarten", ("amenity", "kindergarten")), ("preschool", ("amenity", "kindergarten")),
    ("day_care", ("amenity", "kindergarten")), ("daycare", ("amenity", "kindergarten")),
    ("driving_school", ("amenity", "driving_school")), ("language_school", ("amenity", "language_school")),
    ("university", ("amenity", "university")), ("college", ("amenity", "college")),
    ("school", ("amenity", "school")),
    ("massage", ("shop", "massage")), ("spa", ("shop", "massage")),
    ("beauty", ("shop", "beauty")), ("nail", ("shop", "beauty")), ("cosmetic", ("shop", "beauty")),
    ("motorcycle_repair", ("shop", "motorcycle_repair")), ("motorcycle", ("shop", "motorcycle")),
    ("car_repair", ("shop", "car_repair")), ("auto_repair", ("shop", "car_repair")),
    ("mechanic", ("shop", "car_repair")), ("car_wash", ("shop", "car_repair")),
    ("car_dealer", ("shop", "car")),
    ("clothing", ("shop", "clothes")), ("fashion", ("shop", "clothes")), ("shoe", ("shop", "shoes")),
    ("mobile_phone", ("shop", "mobile_phone")), ("electronics", ("shop", "electronics")),
    ("computer", ("shop", "electronics")), ("jewelry", ("shop", "jewelry")),
    ("furniture", ("shop", "furniture")), ("bookstore", ("shop", "books")), ("book", ("shop", "books")),
    ("hardware", ("shop", "hardware")), ("pet", ("shop", "pet")), ("optical", ("shop", "optician")),
    ("optician", ("shop", "optician")),
    ("place_of_worship", ("amenity", "place_of_worship")), ("church", ("amenity", "place_of_worship")),
    ("temple", ("amenity", "place_of_worship")), ("pagoda", ("amenity", "place_of_worship")),
    ("mosque", ("amenity", "place_of_worship")), ("buddhist", ("amenity", "place_of_worship")),
    ("parking", ("amenity", "parking")),
    ("park", ("leisure", "park")), ("garden", ("leisure", "garden")),
    ("gym", ("leisure", "fitness_centre")), ("fitness", ("leisure", "fitness_centre")),
    ("sports_club", ("leisure", "sports_centre")), ("stadium", ("leisure", "sports_centre")),
    ("cinema", ("amenity", "cinema")), ("movie_theater", ("amenity", "cinema")),
    ("museum", ("tourism", "museum")), ("landmark", ("tourism", "attraction")),
    ("tourist_attraction", ("tourism", "attraction")),
    ("police", ("amenity", "police")), ("post_office", ("amenity", "post_office")),
    ("government", ("office", "government")), ("city_hall", ("office", "government")),
    ("courthouse", ("office", "government")),
    ("bus_station", ("amenity", "bus_station")),
    # ---- bổ sung từ log build 1.2.0 (cụ thể trước, chung chung sau) ----
    ("caf", ("amenity", "cafe")),                       # FSQ "Café" bị mất dấu
    ("night_club", ("amenity", "nightclub")),
    ("breakfast_spot", ("amenity", "restaurant")), ("soup_spot", ("amenity", "restaurant")),
    ("pizzeria", ("amenity", "fast_food")), ("joint", ("amenity", "fast_food")),
    ("automotive_repair", ("shop", "car_repair")), ("auto_dealer", ("shop", "car")),
    ("auto_parts", ("shop", "car_parts")),
    ("shopping_mall", ("shop", "mall")), ("warehouse_club", ("shop", "wholesale")),
    ("tattoo", ("shop", "tattoo")), ("printing", ("shop", "copyshop")),
    ("building_supply", ("shop", "hardware")), ("home_goods", ("shop", "houseware")),
    ("health_food", ("shop", "health_food")), ("sporting_goods", ("shop", "sports")),
    ("bicycle", ("shop", "bicycle")), ("art_gallery", ("tourism", "gallery")),
    ("swimming_pool", ("leisure", "swimming_pool")), ("coworking", ("office", "coworking")),
    ("boutique", ("shop", "clothes")), ("women_s", ("shop", "clothes")), ("men_s", ("shop", "clothes")),
    ("interior_design", ("shop", "interior_decoration")),
    ("real_estate", ("office", "estate_agent")),
    ("travel_service", ("shop", "travel_agency")), ("tour_operator", ("shop", "travel_agency")),
    ("travel_agency", ("shop", "travel_agency")),
    ("holiday_rental", ("tourism", "guest_house")), ("lodging", ("tourism", "hotel")),
    ("historic_site", ("historic", "monument")), ("historic_and_protected", ("historic", "monument")),
    ("religious_organization", ("amenity", "place_of_worship")),
    # nhóm chung chung: để cuối cùng, chỉ dùng khi không khớp gì cụ thể hơn
    ("health_care", ("amenity", "clinic")), ("education", ("amenity", "school")),
    ("food_and_drink", ("amenity", "restaurant")),
    ("shopping", ("shop", "yes")),
]

def _tok(s):
    out = []
    for t in re.split(r"[^a-z0-9]+", s.lower()):
        if t:
            out.append(t[:-1] if len(t) > 3 and t.endswith("s") and not t.endswith("ss") else t)
    return out

_RULES = [(_tok(k), v) for k, v in RULES]

def mapcat(c):
    toks = _tok(c)
    for key, pair in _RULES:
        n = len(key)
        for i in range(len(toks) - n + 1):
            if toks[i:i + n] == key:
                return pair
    return None

def norm(s):
    s = unicodedata.normalize("NFKD", s.replace("đ", "d").replace("Đ", "D"))
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    return re.sub(r"[^a-z0-9]+", "", s)

def main():
    base, out = sys.argv[1], sys.argv[2]
    sources = [a.split(":", 1) for a in sys.argv[3:]]
    shutil.copyfile(base, out)
    db = sqlite3.connect(out); cur = db.cursor()

    grid = set()
    def seen(n, lat, lon):
        cy, cx = int(lat / CELL), int(lon / CELL)
        return any((n, cy + dy, cx + dx) in grid for dy in (-1, 0, 1) for dx in (-1, 0, 1))
    def remember(n, lat, lon):
        grid.add((n, int(lat / CELL), int(lon / CELL)))
    for name, lat, lon in cur.execute("SELECT name, latitude, longitude FROM poi WHERE name != ''"):
        n = norm(name)
        if n: remember(n, lat, lon)

    next_id = cur.execute("SELECT max(id) FROM poi").fetchone()[0] + 1
    total_added = 0
    for tag, path in sources:
        added = dup = skipped = bad = 0
        unmapped = collections.Counter()
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                try:
                    lat, lon = float(row["lat"]), float(row["lon"])
                except (ValueError, KeyError, TypeError):
                    bad += 1; continue
                name = (row.get("name") or "").strip()
                n = norm(name)
                if not n:
                    bad += 1; continue
                if row.get("category") and row.get("subtype"):
                    pair = (row["category"], row["subtype"])
                else:
                    pair = mapcat(row.get("cat") or "")
                    if not pair:
                        unmapped[row.get("cat") or ""] += 1; skipped += 1; continue
                if seen(n, lat, lon):
                    dup += 1; continue
                if row.get("osm_type") and row.get("osm_id"):
                    otype, oid = row["osm_type"], int(row["osm_id"])
                else:
                    otype, oid = tag, int(hashlib.sha1(row["id"].encode()).hexdigest()[:15], 16)
                addr = (row.get("address") or "").strip()
                cur.execute("INSERT OR IGNORE INTO poi(id,osm_type,osm_id,name,category,subtype,latitude,longitude,address)"
                            " VALUES(?,?,?,?,?,?,?,?,?)", (next_id, otype, oid, name, pair[0], pair[1], lat, lon, addr))
                if cur.rowcount == 0:
                    dup += 1; continue
                cur.execute("INSERT INTO poi_rtree(id,min_lon,max_lon,min_lat,max_lat) VALUES(?,?,?,?,?)",
                            (next_id, lon, lon, lat, lat))
                cur.execute("INSERT INTO poi_fts(rowid,name,address,category,subtype) VALUES(?,?,?,?,?)",
                            (next_id, name, addr, pair[0], pair[1]))
                remember(n, lat, lon)
                next_id += 1; added += 1
        db.commit()
        total_added += added
        print(f"[{tag}] thêm {added} | trùng/lặp {dup} | category lạ bỏ {skipped} | dòng lỗi {bad}")
        if unmapped:
            print(f"[{tag}] top category lạ (bổ sung vào RULES nếu muốn):")
            for c, k in unmapped.most_common(40):
                print(f"   {k:7d}  {c}")

    cur.execute("INSERT INTO poi_fts(poi_fts) VALUES('optimize')")
    cur.execute("ANALYZE"); db.commit()
    db.execute("VACUUM"); db.close()
    print(f"TỔNG thêm: {total_added}")

if __name__ == "__main__":
    main()
