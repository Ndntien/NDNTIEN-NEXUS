#!/usr/bin/env python3
"""Lấy POI Việt Nam từ Foursquare Open Source Places (Apache 2.0) ra CSV. Cần: pip install duckdb.
Dùng: python extract_fsq.py <out.csv> [dt=YYYY-MM-DD]   (không đưa dt -> tự lấy bản mới nhất)"""
import sys, duckdb

BUCKET = "s3://fsq-os-places-us-east-1/release"

def build_query(cols, src, out):
    has = lambda c: c in cols
    for need in ("name", "latitude", "longitude", "country", "fsq_place_id"):
        if not has(need):
            raise SystemExit(f"Thiếu cột '{need}'. Các cột có: {list(cols)}")
    if has("fsq_category_labels"):
        cat = ("regexp_replace(lower(trim(regexp_extract(list_extract(fsq_category_labels, 1), '[^>]*$'))), "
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
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-east-1';")
    if len(sys.argv) > 2:
        dt = sys.argv[2]
    else:
        files = [r[0] for r in con.execute(f"SELECT file FROM glob('{BUCKET}/dt=*/places/parquet/places-00000*')").fetchall()]
        if not files:
            raise SystemExit("Không liệt kê được bản FSQ. Truyền dt tay: python extract_fsq.py out.csv dt=2026-11-18")
        dt = sorted(files)[-1].split("/")[-4]
    print("FSQ bản:", dt)
    src = f"{BUCKET}/{dt}/places/parquet/places-*.parquet"
    desc = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{src}')").fetchall()
    cols = {r[0].lower(): r[1] for r in desc}
    print("=== Cột FSQ ===")
    for k, v in cols.items():
        print(f"  {k}: {v[:100]}")
    con.execute(build_query(cols, src, out))
    print("xong:", out)
