#!/usr/bin/env python3
"""Lấy POI Việt Nam từ Foursquare Open Source Places (HuggingFace, cần token) ra CSV.
Từ 10/2025 Foursquare đóng S3 công khai: bản mới chỉ lấy qua HuggingFace sau khi tài khoản được duyệt.
Cần: pip install duckdb ; biến môi trường HF_TOKEN.
Dùng: HF_TOKEN=... python extract_fsq.py <out.csv> [dt=YYYY-MM-DD]   (không đưa dt -> tự tìm bản mới nhất)"""
import os, re, sys, json, urllib.request, duckdb

HF = "hf://datasets/foursquare/fsq-os-places/release"
API = "https://huggingface.co/api/datasets/foursquare/fsq-os-places/tree/main/release"

def latest_dt(token):
    req = urllib.request.Request(API, headers={"Authorization": f"Bearer {token}"})
    items = json.load(urllib.request.urlopen(req, timeout=60))
    return pick_dt(items)

def pick_dt(items):
    dts = sorted(m.group(0) for i in items if (m := re.search(r"dt=\d{4}-\d{2}-\d{2}", i.get("path", ""))))
    if not dts:
        raise SystemExit("Không thấy thư mục dt=... trong dataset (tài khoản đã được duyệt truy cập chưa?)")
    return dts[-1]

def build_query(cols, src, out):
    has = lambda c: c in cols
    for need in ("name", "latitude", "longitude", "country", "fsq_place_id"):
        if not has(need):
            raise SystemExit(f"Thiếu cột '{need}'. Các cột có: {list(cols)}")
    if has("fsq_category_labels"):
        cat = ("regexp_replace(lower(strip_accents(trim(regexp_extract(list_extract(fsq_category_labels, 1), '[^>]*$')))), "
               "'[^a-z0-9]+', '_', 'g')")
    else:
        raise SystemExit(f"Không thấy fsq_category_labels. Các cột có: {list(cols)}")
    where = [
        "country = 'VN'", "name IS NOT NULL AND name <> ''",
        "latitude BETWEEN 8.1 AND 23.5", "longitude BETWEEN 102.1 AND 109.6",
        f"{cat} IS NOT NULL",
    ]
    if has("date_closed"):
        where.append("date_closed IS NULL")
    addr = "concat_ws(', ', " + ", ".join(c for c in ("address", "locality", "region") if has(c)) + ")" \
        if has("address") else "''"
    return f"""
COPY (
  SELECT fsq_place_id AS id, name, longitude AS lon, latitude AS lat, {cat} AS cat, {addr} AS address, NULL AS confidence
  FROM read_parquet('{src}')
  WHERE {' AND '.join(where)}
) TO '{out}' (HEADER, DELIMITER ',');"""

if __name__ == "__main__":
    out = sys.argv[1]
    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        raise SystemExit("Thiếu HF_TOKEN -> bỏ qua Foursquare (xem hướng dẫn tạo secret HF_TOKEN).")
    dt = sys.argv[2] if len(sys.argv) > 2 else latest_dt(token)
    print("FSQ bản:", dt)
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    con.execute(f"CREATE SECRET hf_secret (TYPE HUGGINGFACE, TOKEN '{token}')")
    src = f"{HF}/{dt}/places/parquet/*.parquet"
    desc = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{src}')").fetchall()
    cols = {r[0].lower(): r[1] for r in desc}
    print("=== Cột FSQ ===")
    for k, v in cols.items():
        print(f"  {k}: {v[:100]}")
    con.execute(build_query(cols, src, out))
    print("xong:", out)
