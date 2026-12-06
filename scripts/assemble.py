#!/usr/bin/env python3
"""Assemble the unified IR remote database from public IR code sources.

Sources (CC0 / freely redistributable only):
  - Lucaslhm/Flipper-IRDB (CC0-1.0)

Layout of the source:
  <device_type>/<brand>/<remote>.ir

Output layout:
  database/<device_type>/<Brand>.json   one file per (device_type, brand)
  database/index.json                   global index with counts and metadata
"""

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

DEFAULT_SOURCE_REPO = "Lucaslhm/Flipper-IRDB"
DEFAULT_SOURCE_BRANCH = "main"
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


def assemble(src: Path, out: Path, source_meta: dict):
    if not src.is_dir():
        print(f"error: source directory not found: {src}", file=sys.stderr)
        return 1

    brands = {}
    for ir_file in sorted(src.rglob("*.ir")):
        rel = ir_file.relative_to(src)
        parts = rel.parts
        if any(part in EXCLUDED_DIRS or part.startswith(".") for part in parts):
            continue
        if len(parts) < 2:
            continue

        device_type = parts[0]
        brand = parts[1] if len(parts) > 2 else "Generic"
        remote_name = sanitize_filename(ir_file.stem)

        codes = dedupe(parse_ir_file(ir_file))
        if not codes:
            continue

        entry = brands.setdefault(device_type, {}).setdefault(brand, {})
        entry[remote_name] = {
            "file": str(rel).replace("\\", "/"),
            "code_count": len(codes),
            "codes": codes,
        }

    out.mkdir(parents=True, exist_ok=True)
    index = {
        "format": "ir-remote-database/1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": source_meta,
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
    parser.add_argument("--src", type=Path, help="Path to a local checkout of the source database")
    parser.add_argument("--out", type=Path, default=Path("database"), help="Output directory")
    parser.add_argument("--source-repo", default=DEFAULT_SOURCE_REPO)
    parser.add_argument("--source-branch", default=DEFAULT_SOURCE_BRANCH)
    parser.add_argument("--source-commit", default="", help="Commit SHA of the source used")
    args = parser.parse_args()

    src = args.src
    if src is None:
        src = Path("source-checkout")
        if not src.is_dir():
            print(f"Cloning https://github.com/{args.source_repo} (branch {args.source_branch})...")
            import subprocess

            subprocess.run(
                [
                    "git",
                    "clone",
                    "--depth",
                    "1",
                    "--branch",
                    args.source_branch,
                    f"https://github.com/{args.source_repo}.git",
                    str(src),
                ],
                check=True,
            )

    commit = args.source_commit
    if not commit:
        commit_file = src / ".git" / "FETCH_HEAD"
        if commit_file.is_file():
            for line in commit_file.read_text().splitlines():
                sha = line.split()[0] if line.split() else ""
                if SOURCE_COMMIT_RE.match(sha):
                    commit = sha
                    break

    source_meta = {
        "repo": f"https://github.com/{args.source_repo}",
        "branch": args.source_branch,
        "commit": commit,
        "license": "CC0-1.0",
    }
    return assemble(src, args.out, source_meta)


if __name__ == "__main__":
    sys.exit(main())
