#!/usr/bin/env python3
"""Assemble the unified IR remote database from Flipper-IRDB (CC0-1.0).

Source layout:
  <device_type>/<brand>/<remote>.ir

The `_Converted_` directory (conversions from other formats) is excluded.

Output layout:
  database/<device_type>/<Brand>.json   one file per (device_type, brand)
  database/index.json                   global index with counts and metadata
"""

import argparse
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

SOURCE_REPO = "Lucaslhm/Flipper-IRDB"
SOURCE_BRANCH = "main"
SOURCE_COMMIT_MIN = "2319685f2cbf0cd3f809609622cade14d24fb819"
EXCLUDED_DIRS = {"_Converted_", ".git"}
SOURCE_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")


def parse_ir_file(path: Path):
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()

    codes = []
    current = {}

    def flush():
        nonlocal current
        if current.get("name"):
            codes.append(current)
        current = {}

    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip()

        if key == "name":
            flush()
            current["name"] = value
        elif key == "type":
            current["type"] = value
        elif key == "protocol":
            current["protocol"] = value
        elif key == "address":
            current["address"] = value.replace(" ", "")
        elif key == "command":
            current["command"] = value.replace(" ", "")
        elif key == "frequency":
            try:
                current["frequency"] = int(value)
            except ValueError:
                pass
        elif key == "duty_cycle":
            try:
                current["duty_cycle"] = float(value)
            except ValueError:
                pass
        elif key == "data":
            current["data"] = [int(p) for p in value.split() if p.lstrip("-").isdigit()]
    flush()

    return [c for c in codes if c.get("type") in ("parsed", "raw")]


def dedupe(codes):
    seen = set()
    out = []
    for code in codes:
        key = json.dumps(code, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        out.append(code)
    return out


def sanitize_filename(name: str) -> str:
    name = name.strip().replace("/", "_").replace("\\", "_")
    name = re.sub(r"\s+", "_", name)
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return name or "Generic"


def normalize_type(name: str) -> str:
    return re.sub(r"\s+", "_", name.strip())


def collect(src: Path):
    brands = {}
    for ir_file in sorted(src.rglob("*.ir")):
        rel = ir_file.relative_to(src)
        parts = rel.parts
        if any(part in EXCLUDED_DIRS or part.startswith(".") for part in parts):
            continue
        if len(parts) < 2:
            continue
        device_type = normalize_type(parts[0])
        brand = normalize_type(parts[1]) if len(parts) > 2 else "Generic"
        codes = dedupe(parse_ir_file(ir_file))
        if not codes:
            continue
        brands.setdefault(device_type, {}).setdefault(brand, {})[
            sanitize_filename(ir_file.stem)
        ] = {
            "file": str(rel).replace("\\", "/"),
            "code_count": len(codes),
            "codes": codes,
        }
    return brands


def resolve_src(src_arg: str) -> Path:
    src = Path(src_arg) if src_arg else Path("source-" + SOURCE_REPO.split("/")[-1])
    if not src.is_dir():
        print(f"Cloning https://github.com/{SOURCE_REPO} (branch {SOURCE_BRANCH})...")
        subprocess.run(
            [
                "git",
                "clone",
                "--depth",
                "1",
                "--branch",
                SOURCE_BRANCH,
                f"https://github.com/{SOURCE_REPO}.git",
                str(src),
            ],
            check=True,
        )
    return src


def find_commit(src: Path, override: str) -> str:
    if override:
        return override
    fetch_head = src / ".git" / "FETCH_HEAD"
    if fetch_head.is_file():
        for line in fetch_head.read_text().splitlines():
            sha = line.split()[0] if line.split() else ""
            if SOURCE_COMMIT_RE.match(sha):
                return sha
    return ""


def assemble(src: Path, out: Path, commit: str):
    brands = collect(src)

    out.mkdir(parents=True, exist_ok=True)
    index = {
        "format": "ir-remote-database/1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": {
            "repo": f"https://github.com/{SOURCE_REPO}",
            "branch": SOURCE_BRANCH,
            "commit": commit,
            "license": "CC0-1.0",
            "license_scope": f"Covers commits >= {SOURCE_COMMIT_MIN[:7]}",
        },
        "device_types": [],
    }

    total_remotes = 0
    total_codes = 0
    for device_type in sorted(brands):
        type_dir = out / sanitize_filename(device_type)
        type_dir.mkdir(parents=True, exist_ok=True)
        type_entry = {"name": device_type, "brands": 0, "remotes": 0, "codes": 0, "files": []}

        for brand in sorted(brands[device_type]):
            remotes = brands[device_type][brand]
            remote_count = len(remotes)
            code_count = sum(r["code_count"] for r in remotes.values())
            payload = {
                "device_type": device_type,
                "brand": brand,
                "remote_count": remote_count,
                "code_count": code_count,
                "remotes": remotes,
            }
            filename = sanitize_filename(brand) + ".json"
            with (type_dir / filename).open("w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))

            type_entry["brands"] += 1
            type_entry["remotes"] += remote_count
            type_entry["codes"] += code_count
            type_entry["files"].append(f"{sanitize_filename(device_type)}/{filename}")
            total_remotes += remote_count
            total_codes += code_count

        index["device_types"].append(type_entry)

    index["totals"] = {"device_types": len(index["device_types"]), "remotes": total_remotes, "codes": total_codes}
    with (out / "index.json").open("w", encoding="utf-8") as fh:
        json.dump(index, fh, ensure_ascii=False, indent=2)

    print(
        f"Assembled {len(index['device_types'])} device types, "
        f"{total_remotes} remotes, {total_codes} codes into {out}"
    )
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--src", help="Path to a local checkout of Flipper-IRDB (cloned if missing)")
    parser.add_argument("--out", type=Path, default=Path("database"), help="Output directory")
    parser.add_argument("--source-commit", default="", help="Commit SHA of the source used")
    args = parser.parse_args()

    src = resolve_src(args.src)
    if not src.is_dir():
        print(f"error: source directory not found: {src}", file=sys.stderr)
        return 1
    return assemble(src, args.out, find_commit(src, args.source_commit))


if __name__ == "__main__":
    sys.exit(main())
