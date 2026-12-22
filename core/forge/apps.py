"""Internal, local-only add-ins. Never extract archive paths or execute package scripts here."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import zipfile

FILES = ("app.js", "index.html", "manifest.json", "style.css")
PERMS = {"files.readSelected", "files.saveAs", "ai.generate", "camera"}
LIMIT = 2 * 1024 * 1024


def ensure(condition, reason="Invalid package"):
    if not condition:
        raise ValueError(reason)


def unique(pairs):
    ensure(len(dict(pairs)) == len(pairs))
    return dict(pairs)


def inspect(data):
    ensure(len(data) <= LIMIT)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        ensure(sorted(archive.namelist()) == list(FILES))
        assets = {}
        for item in archive.infolist():
            ensure(item.orig_filename == item.filename and not stat.S_ISLNK(item.external_attr >> 16))
            ensure(item.compress_type == zipfile.ZIP_STORED and item.file_size <= LIMIT)
            assets[item.filename] = archive.read(item).decode("utf-8-sig")
    m = json.loads(assets.pop("manifest.json"), object_pairs_hook=unique)
    ensure(set(m) == {"manifestVersion", "id", "version", "name", "entry", "permissions"})
    ensure(type(m["manifestVersion"]) is int and m["manifestVersion"] == 1)
    ensure(m["entry"] == "index.html" and re.fullmatch(r"[a-z][a-z0-9-]*(\.[a-z][a-z0-9-]*){2,5}", m["id"]))
    ensure(len(m["id"]) <= 100 and re.fullmatch(r"(0|[1-9]\d{0,5})(\.(0|[1-9]\d{0,5})){2}", m["version"], re.ASCII))
    ensure(isinstance(m["name"], str) and 0 < len(m["name"].strip()) <= 60 and m["name"].isprintable())
    p = m["permissions"]
    ensure(isinstance(p, list) and len(set(p)) == len(p) and set(p) <= PERMS)
    ensure("<head>" in assets["index.html"] and all(assets.values()))
    return dict(manifest=m, digest=hashlib.sha256(data).hexdigest(), assets=assets)


def pack(folder):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name in FILES:
            path = Path(folder) / name
            ensure(not path.is_symlink() and path.stat().st_size <= LIMIT)
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            z.writestr(info, path.read_text(encoding="utf-8-sig").encode())
    data = out.getvalue()
    inspect(data)
    return data


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(data)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def bounded(path):
    with open(path, "rb") as f:
        return f.read(LIMIT + 1)


def manage(root, action, key="", path=None):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    index = root / "registry.json"
    registry = json.loads(index.read_text("utf8")) if index.exists() else {}

    def blob(digest):
        ensure(re.fullmatch("[0-9a-f]{64}", digest))
        return root / (digest + ".dfapp")

    def verified(record):
        app = inspect(bounded(blob(record["digest"])))
        ensure(app["digest"] == record["digest"] and app["manifest"] == record["manifest"], "Integrity check failed")
        return app

    if action == "list":
        return list(registry.values())
    if action in ("inspect", "install"):
        data = bounded(path)
        app = inspect(data)
        app.pop("assets")
        if action == "inspect":
            return app
        ensure(key == app["digest"], "Approval mismatch")
        mid = app["manifest"]["id"]
        previous = registry.get(mid)
        if previous:
            old = previous["manifest"]["version"]
            ensure(list(map(int, app["manifest"]["version"].split("."))) > list(map(int, old.split("."))), "Increase the version")
            previous.pop("previous", None)
        atomic(blob(key), data)
        registry[mid] = dict(app, enabled=True, previous=previous)
    else:
        current = registry[key]
        if action == "open":
            ensure(current["enabled"], "Disabled")
            return verified(current)
        if action == "rollback":
            ensure(current.get("previous"))
            verified(current["previous"])
            registry[key] = current["previous"]
        elif action in ("enable", "disable"):
            current["enabled"] = action == "enable"
        elif action == "remove":
            del registry[key]
        else:
            raise ValueError("Unknown operation")
    atomic(index, json.dumps(registry).encode())
    keep = {r["digest"] for v in registry.values() for r in (v, v.get("previous")) if r}
    for item in root.glob("*.dfapp"):
        if item.stem not in keep and re.fullmatch("[0-9a-f]{64}", item.stem):
            item.unlink(missing_ok=True)
    return list(registry.values())


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "pack":
        package = pack(sys.argv[2])
        Path(sys.argv[3]).write_bytes(package)
        print(inspect(package)["digest"])
    else:
        try:
            args = json.load(sys.stdin)
            if "method" in args:
                from .app_services import service
                result = service(**args)
            else:
                result = manage(**args)
            print(json.dumps({"value": result}, ensure_ascii=False))
        except Exception as exc:
            print(json.dumps({"error": str(exc) if type(exc) is ValueError else "Operation failed"}))
