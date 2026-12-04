#!/usr/bin/env python3
"""Đóng gói DB thành zip + sinh latest.json / manifest.json.
Dùng: python package_release.py <nexus_core.db> <version> <outdir>"""
import sys, os, json, zipfile, hashlib

db, ver, outdir = sys.argv[1:4]
os.makedirs(outdir, exist_ok=True)
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest().upper()

zname = f"nexus_core_v{ver}.zip"
zpath = os.path.join(outdir, zname)
with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(db, "nexus_core.db")

tag = f"nexus-v{ver}"
repo = "https://github.com/Ndntien/NDNTIEN-NEXUS"
doc = {
    "product": "NDNTIEN NEXUS", "version": ver, "release_tag": tag,
    "release_url": f"{repo}/releases/tag/{tag}",
    "download": {"filename": zname, "url": f"{repo}/releases/download/{tag}/{zname}",
                 "size_bytes": os.path.getsize(zpath), "sha256": sha(zpath)},
    "database": {"filename": "nexus_core.db", "sha256": sha(db)},
    "manifest_url": f"{repo}/releases/download/{tag}/manifest.json",
}
for name in ("latest.json", "manifest.json"):
    with open(os.path.join(outdir, name), "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
print(json.dumps(doc, indent=2))
