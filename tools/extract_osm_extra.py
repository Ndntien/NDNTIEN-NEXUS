#!/usr/bin/env python3
"""Lấy POI từ OSM bản mới (Geofabrik .pbf) để bù cho DB cũ. Cần: pip install osmium.
Dùng: python extract_osm_extra.py <vietnam.osm.pbf> <out.csv> [--extra]
  --extra : lấy thêm place (ấp/khu phố/phường...) và toà nhà có tên (category MỚI, app có thể chưa hiển thị)"""
import sys, csv, osmium

KEYS = ["amenity", "shop", "tourism", "leisure", "office", "craft", "healthcare", "historic",
        "man_made", "aeroway", "emergency"]
PLACES = {"city", "town", "village", "hamlet", "suburb", "neighbourhood", "quarter", "locality"}
extra = "--extra" in sys.argv

class H(osmium.SimpleHandler):
    def __init__(self, w):
        super().__init__(); self.w = w; self.n = 0
    def pick(self, tags):
        for k in KEYS:
            v = tags.get(k)
            if v and v != "no":
                return k, v
        if extra:
            p = tags.get("place")
            if p in PLACES:
                return "place", p
            b = tags.get("building")
            if b and b != "no":
                return "building", b
        return None
    def addr(self, t):
        parts = [t.get("addr:housenumber"), t.get("addr:street"),
                 t.get("addr:city") or t.get("addr:district"), t.get("addr:province") or t.get("addr:state")]
        return ", ".join(p for p in parts if p)
    def emit(self, kind, obj_id, tags, lat, lon):
        name = tags.get("name")
        if not name: return
        pr = self.pick(tags)
        if not pr: return
        self.w.writerow([f"{kind}{obj_id}", name, lon, lat, "", self.addr(tags), "", pr[0], pr[1], kind, obj_id])
        self.n += 1
    def node(self, n):
        if n.tags and n.location.valid():
            self.emit("node", n.id, n.tags, n.location.lat, n.location.lon)
    def way(self, w):
        if not w.tags or not w.tags.get("name"): return
        pts = [(nd.lat, nd.lon) for nd in w.nodes if nd.location.valid()]
        if not pts: return
        lat = sum(p[0] for p in pts) / len(pts); lon = sum(p[1] for p in pts) / len(pts)
        self.emit("way", w.id, w.tags, lat, lon)

if __name__ == "__main__":
    pbf, out = sys.argv[1], sys.argv[2]
    with open(out, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["id", "name", "lon", "lat", "cat", "address", "confidence", "category", "subtype", "osm_type", "osm_id"])
        h = H(wr)
        h.apply_file(pbf, locations=True)
        print("OSM extra:", h.n, "dòng ->", out)
