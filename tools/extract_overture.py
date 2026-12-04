#!/usr/bin/env python3
"""Lấy POI Việt Nam từ Overture Maps (places) ra CSV. Cần: pip install duckdb.
Dùng: python extract_overture.py <release> <out.csv> [min_confidence=0.5]
Tự dò cột thật của dữ liệu (schema Overture hay đổi tên cột) và in cấu trúc ra log."""
import sys, duckdb

release, out = sys.argv[1], sys.argv[2]
minconf = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
src = f"s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*"


def build_query(cols, src, out, minconf):
    """cols: {tên_cột_viết_thường: kiểu}. Trả về (câu SQL, ghi chú)."""
    notes = []
    has = lambda c: c in cols
    is_struct_with = lambda c, f: has(c) and "struct" in cols[c].lower() and f in cols[c].lower()

    # tên
    if is_struct_with("names", "primary"):
        name = "names.\"primary\""
    elif has("name"):
        name = "name"
    else:
        raise SystemExit(f"Không thấy cột tên. Các cột: {list(cols)}")

    # toạ độ
    if has("bbox"):
        lon, lat = "bbox.xmin", "bbox.ymin"
        pre = ""
    else:
        pre = "INSTALL spatial; LOAD spatial;"
        lon, lat = "ST_X(geometry)", "ST_Y(geometry)"
        notes.append("bbox không có, dùng geometry")

    # category: ưu tiên taxonomy.primary, rồi categories.primary, rồi basic_category
    if is_struct_with("taxonomy", "primary"):
        cat = "taxonomy.\"primary\""
    elif is_struct_with("categories", "primary"):
        cat = "categories.\"primary\""
    elif has("basic_category"):
        cat = "basic_category"
    else:
        raise SystemExit(f"Không thấy cột category. Các cột: {list(cols)}")
    notes.append(f"category lấy từ: {cat}")

    where = [
        f"{lon} BETWEEN 102.1 AND 109.6",
        f"{lat} BETWEEN 8.1 AND 23.5",
        f"{name} IS NOT NULL AND {name} <> ''",
        f"{cat} IS NOT NULL",
    ]
    if has("addresses"):
        where.append("addresses[1].country = 'VN'")
        addr = "concat_ws(', ', addresses[1].freeform, addresses[1].locality, addresses[1].region)"
    else:
        addr = "''"
        notes.append("CẢNH BÁO: không có cột addresses, chỉ lọc theo khung toạ độ (có thể lẫn Lào/Campuchia)")
    if has("confidence"):
        where.append(f"confidence >= {minconf}")
        conf = "confidence"
    else:
        conf = "NULL"
    if has("operating_status"):
        where.append("coalesce(operating_status, 'open') NOT IN ('permanently_closed', 'temporarily_closed')")

    sql = f"""
COPY (
  SELECT id, {name} AS name, {lon} AS lon, {lat} AS lat, {cat} AS cat, {addr} AS address, {conf} AS confidence
  FROM read_parquet('{src}', hive_partitioning=1)
  WHERE {' AND '.join(where)}
) TO '{out}' (HEADER, DELIMITER ',');"""
    return pre, sql, notes


if __name__ == "__main__":
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
    desc = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{src}', hive_partitioning=1)").fetchall()
    cols = {r[0].lower(): r[1] for r in desc}
    print("=== Cấu trúc cột của dữ liệu places ===")
    for k, v in cols.items():
        print(f"  {k}: {v[:140]}")
    pre, sql, notes = build_query(cols, src, out, minconf)
    for n in notes:
        print(">>", n)
    if pre:
        con.execute(pre)
    con.execute(sql)
    print("xong:", out)
