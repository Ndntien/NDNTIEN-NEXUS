#!/usr/bin/env python3
"""Đọc latest.json, tăng số giữa: 1.1.0 -> 1.2.0. Dùng: python next_version.py latest.json"""
import json, sys
v = json.load(open(sys.argv[1], encoding="utf-8"))["version"].split(".")
print(f"{v[0]}.{int(v[1]) + 1}.0")
