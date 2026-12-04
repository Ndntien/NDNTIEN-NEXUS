#!/usr/bin/env python3
"""Lấy POI Việt Nam từ Overture Maps (places) ra CSV. Cần: pip install duckdb.
Dùng: python extract_overture.py <release> <out.csv> [min_confidence=0.5]
Release xem ở https://docs.overturemaps.org/release-calendar/ (dạng 2026-11-19.0)."""
import sys, duckdb

release, out = sys.argv[1], sys.argv[2]
minconf = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5

con = duckdb.connect()
con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
src = f"s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*"
con.execute(f"""
COPY (
  SELECT id,
         names.primary AS name,
         bbox.xmin AS lon,
         bbox.ymin AS lat,
         categories.primary AS cat,
         concat_ws(', ', addresses[1].freeform, addresses[1].locality, addresses[1].region) AS address,
         confidence
  FROM read_parquet('{src}', hive_partitioning=1)
  WHERE bbox.xmin BETWEEN 102.1 AND 109.6
    AND bbox.ymin BETWEEN 8.1 AND 23.5
    AND addresses[1].country = 'VN'
    AND names.primary IS NOT NULL AND names.primary <> ''
    AND categories.primary IS NOT NULL
    AND confidence >= {minconf}
    AND coalesce(operating_status, 'open') NOT IN ('permanently_closed', 'temporarily_closed')
) TO '{out}' (HEADER, DELIMITER ',');
""")
print("xong:", out)
