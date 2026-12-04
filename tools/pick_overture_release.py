#!/usr/bin/env python3
"""In ra release Overture mới nhất đọc được (dò lịch phát hành, thử từ mới tới cũ). Cần: pip install duckdb."""
import re, sys, json, datetime, urllib.request, duckdb

URLS = ["https://docs.overturemaps.org/release-calendar.json",
        "https://cdn.jsdelivr.net/gh/OvertureMaps/docs@main/static/release-calendar.json"]
text = ""
for u in URLS:
    try:
        text = urllib.request.urlopen(u, timeout=30).read().decode("utf-8", "ignore"); break
    except Exception as e:
        print("không lấy được", u, e, file=sys.stderr)
today = datetime.date.today().isoformat()
cands = sorted({m for m in re.findall(r"\d{4}-\d{2}-\d{2}\.\d+", text) if m[:10] <= today}, reverse=True)
con = duckdb.connect(); con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
for rel in cands[:6]:
    try:
        con.execute(f"DESCRIBE SELECT * FROM read_parquet('s3://overturemaps-us-west-2/release/{rel}/theme=places/type=place/*', hive_partitioning=1)")
        print(rel); sys.exit(0)
    except Exception as e:
        print("bỏ qua", rel, str(e)[:80], file=sys.stderr)
sys.exit("Không tìm được release Overture dùng được")
