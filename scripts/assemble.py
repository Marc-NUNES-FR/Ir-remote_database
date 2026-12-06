#!/usr/bin/env python3
"""Assemble the unified IR remote database from public IR code sources.

Sources:
  - Lucaslhm/Flipper-IRDB (CC0-1.0, freely redistributable)
  - probonopd/irdb (custom permission license: attribution notice required,
    project must be informed via an issue prior to use, see LICENSE note
    in the README and NOTICE)

Source layouts:
  Flipper-IRDB:  <device_type>/<brand>/<remote>.ir
  irdb:          codes/<brand>/<device_type>/<remote>.csv

Output layout:
  database/<device_type>/<Brand>.json   one file per (device_type, brand)
  database/index.json                   global index with counts and metadata
"""

import argparse
import csv
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

SOURCES = {
    "flipper-irdb": {
        "repo": "Lucaslhm/Flipper-IRDB",
        "branch": "main",
        "license": "CC0-1.0",
        "layout": "flipper",
    },
    "irdb": {
        "repo": "probonopd/irdb",
        "branch": "master",
        "license": "irdb-custom-permission",
        "license_url": "https://github.com/probonopd/irdb/blob/master/LICENSE.md",
        "layout": "irdb",
    },
}

IRDB_NOTICE = (
    "Contains/accesses irdb by Simon Peter and contributors, used under permission. "
    "For licensing details and for information on how to contribute to the database, "
    "see https://github.com/probonopd/irdb"
)

EXCLUDED_DIRS = {"_Converted_", ".git"}

IRDB_TYPE_ALIASES = {
    "tv": "TVs",
    "unknown_tv": "TVs",
    "plasma": "TVs",
    "universal_tv_remote": "Universal_TV_Remotes",
    "dvd player": "DVD_Players",
    "unknown_dvd": "DVD_Players",
    "cd player": "CD_Players",
    "receiver": "Audio_and_Video_Receivers",
    "pre-amplifier": "Audio_and_Video_Receivers",
    "amplifier": "Audio_and_Video_Receivers",
    "surround processor": "Audio_and_Video_Receivers",
    "video projector": "Projectors",
    "projector": "Projectors",
    "vcr": "VCR",
    "unknown_vcr": "VCR",
    "cable box": "Cable_Boxes",
    "laser disc": "Laserdisc",
    "monitor": "Monitors",
    "satellite": "TV_Tuner",
    "unknown_sat": "TV_Tuner",
    "dss": "TV_Tuner",
    "blu-ray": "Blu-Ray",
    "bluray": "Blu-Ray",
}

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


def parse_irdb_csv_file(path: Path):
    codes = []
    with path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            try:
                code = {
                    "name": (row.get("functionname") or "").strip(),
                    "type": "parsed",
                    "protocol": (row.get("protocol") or "").strip(),
                    "device": int(row["device"]),
                    "subdevice": int(row["subdevice"]),
                    "function": int(row["function"]),
                }
            except (KeyError, TypeError, ValueError):
                continue
            if not code["name"] or not code["protocol"]:
                continue
            codes.append(code)
    return codes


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


def add_remote(brands, device_type, brand, source_id, remote_name, codes, extra=None):
    if not codes:
        return
    remote = {
        "source": source_id,
        "file": extra.pop("file", None),
        "code_count": len(codes),
        "codes": codes,
    }
    if extra:
        remote.update(extra)
    brands.setdefault(device_type, {}).setdefault(brand, {})[
        f"{source_id}:{remote_name}"
    ] = remote


def collect_flipper(src: Path, source_id: str, brands):
    count = 0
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
        add_remote(
            brands,
            device_type,
            brand,
            source_id,
            sanitize_filename(ir_file.stem),
            codes,
            {"file": str(rel).replace("\\", "/")},
        )
        count += 1
    return count


def collect_irdb(src: Path, source_id: str, brands):
    count = 0
    for csv_file in sorted(src.rglob("*.csv")):
        rel = csv_file.relative_to(src)
        parts = rel.parts
        if any(part in EXCLUDED_DIRS or part.startswith(".") for part in parts):
            continue
        if len(parts) < 3 or parts[0] != "codes":
            continue
        brand = normalize_type(parts[1])
        raw_type = parts[2] if len(parts) > 3 else "Unknown"
        device_type = IRDB_TYPE_ALIASES.get(raw_type.strip().lower())
        extra = {"file": str(rel).replace("\\", "/")}
        if device_type is None:
            device_type = "Miscellaneous"
            extra["category"] = raw_type
        codes = dedupe(parse_irdb_csv_file(csv_file))
        add_remote(
            brands,
            device_type,
            brand,
            source_id,
            sanitize_filename(csv_file.stem),
            codes,
            extra,
        )
        count += 1
    return count


COLLECTORS = {"flipper": collect_flipper, "irdb": collect_irdb}


def resolve_source(source_id, meta, src_args, commits):
    src = src_args.get(source_id)
    src = Path(src) if src is not None else Path(f"source-{source_id}")
    if not src.is_dir():
        print(f"Cloning https://github.com/{meta['repo']} (branch {meta['branch']})...")
        subprocess.run(
            [
                "git",
                "clone",
                "--depth",
                "1",
                "--branch",
                meta["branch"],
                f"https://github.com/{meta['repo']}.git",
                str(src),
            ],
            check=True,
        )
    commit = commits.get(source_id, "")
    if not commit:
        fetch_head = src / ".git" / "FETCH_HEAD"
        if fetch_head.is_file():
            for line in fetch_head.read_text().splitlines():
                sha = line.split()[0] if line.split() else ""
                if SOURCE_COMMIT_RE.match(sha):
                    commit = sha
                    break
    return src, commit


def assemble(src_args, out: Path, commits):
    brands = {}
    source_stats = {}

    for source_id, meta in SOURCES.items():
        src, commit = resolve_source(source_id, meta, src_args, commits)
        if not src.is_dir():
            print(f"error: source directory not found for {source_id}: {src}", file=sys.stderr)
            return 1
        files = COLLECTORS[meta["layout"]](src, source_id, brands)
        source_stats[source_id] = {"files": files, "commit": commit}

    out.mkdir(parents=True, exist_ok=True)
    index = {
        "format": "ir-remote-database/2",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": [],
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

    for source_id, meta in SOURCES.items():
        entry = {
            "id": source_id,
            "repo": f"https://github.com/{meta['repo']}",
            "branch": meta["branch"],
            "license": meta["license"],
            "license_url": meta.get("license_url"),
            "commit": source_stats[source_id]["commit"],
            "files": source_stats[source_id]["files"],
        }
        if source_id == "irdb":
            entry["notice"] = IRDB_NOTICE
        index["sources"].append(entry)

    index["totals"] = {"device_types": len(index["device_types"]), "remotes": total_remotes, "codes": total_codes}
    with (out / "index.json").open("w", encoding="utf-8") as fh:
        json.dump(index, fh, ensure_ascii=False, indent=2)

    for source_id in SOURCES:
        print(
            f"Source {source_id}: {source_stats[source_id]['files']} files "
            f"(commit {source_stats[source_id]['commit'] or 'unknown'})"
        )
    print(
        f"Assembled {len(index['device_types'])} device types, "
        f"{total_remotes} remotes, {total_codes} codes into {out}"
    )
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--src",
        action="append",
        default=[],
        metavar="SOURCE_ID=PATH",
        help="Path to a local checkout of a source (e.g. --src irdb=/path/to/irdb). "
        "Sources not provided are cloned automatically.",
    )
    parser.add_argument("--out", type=Path, default=Path("database"), help="Output directory")
    parser.add_argument("--source-commit", action="append", default=[], metavar="SOURCE_ID=SHA")
    args = parser.parse_args()

    src_args = dict(arg.split("=", 1) for arg in args.src)
    commits = dict(arg.split("=", 1) for arg in args.source_commit)
    return assemble(src_args, args.out, commits)


if __name__ == "__main__":
    sys.exit(main())
