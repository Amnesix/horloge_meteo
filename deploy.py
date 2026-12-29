#!/usr/bin/env python3
# deploy.py — à lancer après avoir modifié l'app
import datetime
import hashlib
import json
import os
import pathlib
import shutil

SRC = pathlib.Path("/home/jean/dev/presto/horloge_meteo"
                   )  # contient app/ (pas main.py ni ota.py)
ROOT = pathlib.Path("/home/jean/dev/presto/deploy")
stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
rel = ROOT / "releases" / stamp

shutil.copytree(SRC,
                rel,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".*",
                                              "*.svg", "*.png", "conv_img",
                                              "deploy*", "mapping.py",
                                              "secret.py", "maj.sh",
                                              "README.md", "meteo_pos.py"))

files = {
    p.relative_to(rel).as_posix(): {
        "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        "size": p.stat().st_size,
    }
    for p in sorted(rel.rglob("*")) if p.is_file()
}

# fichiers disparus par rapport à la release précédente
prev = sorted((ROOT / "releases").iterdir())[-2:]  # avant la nouvelle
old = set()
for r in prev:
    if r != rel and (r / "version.json").exists():
        old |= set(json.loads((r / "version.json").read_text())["files"])
delete = sorted(old - set(files))

(rel / "version.json").write_text(
    json.dumps({
        "version": stamp,
        "files": files,
        "delete": delete
    }, indent=1))

# bascule atomique du lien "current"
cur = ROOT / "current"
tmp = ROOT / "current.tmp"
tmp.unlink(missing_ok=True)
tmp.symlink_to(pathlib.Path("releases") / stamp)
os.replace(tmp, cur)
print(f"déployé {stamp} : {len(files)} fichiers, {len(delete)} suppressions")
