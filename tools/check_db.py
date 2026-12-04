#!/usr/bin/env python3
"""Kiểm tra DB trước khi phát hành. Dùng: python check_db.py <db> <số_điểm_tối_thiểu>"""
import sys, sqlite3
db, minimum = sys.argv[1], int(sys.argv[2])
c = sqlite3.connect(db)
ok = c.execute("PRAGMA integrity_check").fetchone()[0]
n = [c.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("poi", "poi_rtree", "poi_fts")]
print("integrity:", ok, "| poi/rtree/fts:", n)
if ok != "ok" or len(set(n)) != 1 or n[0] < minimum:
    sys.exit("DB KHÔNG ĐẠT, dừng phát hành")
print("DB đạt")
