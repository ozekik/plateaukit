"""Run python -m tools.update_catalog [--snapshot FILE | --save-snapshot FILE].

Combine the official portal and CKAN search. The portal can lag new releases,
and package_search omits some portal datasets (notably Takeshiba). Preserve
historical IDs so installed datasets and pinned scripts keep working.
"""

import argparse
import json
import re
from pathlib import Path

import requests
from lxml import html

from plateaukit.download.downloader import API_URL
from plateaukit.download.list import base_city_list

PORTAL = "https://front.geospatial.jp/plateau_portal_site/"
HOMEPAGE = "https://www.geospatial.jp/ckan/dataset/"
CATALOG = Path(__file__).resolve().parents[1] / "plateaukit/download/list.py"
RENAMED = {"plateau-41424-kohoku-machi-2022": "plateau-41424-kouhoku-machi-2022"}
SPECIAL = {
    "plateau-tokyo23ku": ("東京都23区", "2020"),
    "plateau-tokyo23ku-2022": ("東京都23区", "2022"),
    "plateau-tokyo-takeshiba-2023": ("東京都サンプルデータ（竹芝モデル）", "2023"),
    "plateau-27999-osaka-shi-2025": ("大阪府大阪市（大阪・関西万博会場）", "2025"),
}


def _request(session, action, **params):
    response = session.get(f"{API_URL}/action/{action}", params=params, timeout=120)
    response.raise_for_status()
    data = response.json()
    if not data["success"]:
        raise RuntimeError(data["error"])
    return data["result"]


def fetch_packages(session):
    response = session.get(PORTAL, timeout=60)
    response.raise_for_status()
    links = html.fromstring(response.content).xpath("//a/@href")
    listed = {
        link.removeprefix(HOMEPAGE).rstrip("/")
        for link in links
        if link.startswith(HOMEPAGE + "plateau-")
    }
    if not listed:
        raise ValueError("No PLATEAU links found on the portal")

    packages = {}
    while True:
        page = _request(
            session, "package_search", q="plateau", rows=500, start=len(packages)
        )
        for package in page["results"]:
            name = package["name"]
            if name in packages:
                raise ValueError(f"Duplicate CKAN result: {name}")
            packages[name] = package
        if len(packages) >= page["count"]:
            break
        if not page["results"]:
            raise ValueError("Incomplete CKAN response")

    for name in sorted(listed - packages.keys()):
        packages[name] = _request(session, "package_show", id=name)
    return list(packages.values())


def _records(packages):
    for package in packages:
        dataset_id = package["name"]
        if dataset_id in SPECIAL:
            city_name, version = SPECIAL[dataset_id]
        elif re.fullmatch(r"plateau-\d{5}-.+-\d{4}", dataset_id):
            city_name = package["area"].split(",")[-1].replace("_", "")
            version = dataset_id[-4:]
        else:
            continue
        found = False
        for resource in package["resources"]:
            name = resource["name"]
            if not name.startswith("CityGML"):
                continue
            match = re.fullmatch(r"CityGML(?:（v(\d+)）)?", name)
            if not match or not resource["id"] or not resource["url"]:
                raise ValueError(f"Review resource {dataset_id}: {name}")
            found = True
            yield {
                "dataset_id": dataset_id,
                "city_name": city_name,
                "homepage": HOMEPAGE + dataset_id,
                "citygml": resource["id"],
                "spec": match[1] or "1",
                "version": version,
            }
        if not found:
            raise ValueError(f"No CityGML resources for {dataset_id}")


def merge(packages, previous):
    records = {}
    defaults = set()
    for row in previous:
        key = (row["dataset_id"], row["spec"])
        if row.get("latest") or row.get("default"):
            defaults.add(key)
        records[key] = {k: v for k, v in row.items() if k not in ("latest", "default")}

    seen = set()
    for row in _records(packages):
        key = (row["dataset_id"], row["spec"])
        if key in seen:
            raise ValueError(f"Ambiguous resources for {key}")
        records[key] = row
        seen.add(key)
    if not seen:
        raise ValueError("Empty catalog")

    # Keep the original spelling usable after a package is renamed upstream.
    for (dataset_id, spec), row in records.items():
        if dataset_id in RENAMED:
            updated = records[RENAMED[dataset_id], spec]
            row.update(updated, dataset_id=dataset_id)

    latest = {}
    for key in sorted(seen):
        dataset_id, spec = key
        group = (
            dataset_id.split("-")[1]
            if dataset_id not in SPECIAL
            else records[key]["city_name"]
        )
        rank = (records[key]["version"], int(spec))
        if group not in latest or rank > latest[group][0]:
            latest[group] = rank, key

    for _, key in latest.values():
        records[key]["latest"] = True
    for key in defaults:
        row = records[key]
        if not row.get("latest") and not any(
            other["dataset_id"] == row["dataset_id"] and other.get("latest")
            for other in records.values()
        ):
            row["default"] = True
    return sorted(records.values(), key=lambda r: (r["dataset_id"], -int(r["spec"])))


def render(records):
    lines = [
        "# Generated by python -m tools.update_catalog",
        "from .catalog import build_city_list as _build_city_list",
        "",
        "base_city_list = [",
    ]
    for record in records:
        lines.append("    {")
        for key, value in record.items():
            literal = "True" if value is True else json.dumps(value, ensure_ascii=False)
            lines.append(f'        "{key}": {literal},')
        lines.append("    },")
    lines.extend(["]", "", "city_list = _build_city_list(base_city_list)", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--snapshot", type=Path)
    source.add_argument("--save-snapshot", type=Path)
    parser.add_argument("--output", type=Path, default=CATALOG)
    args = parser.parse_args()
    if args.snapshot:
        packages = json.loads(args.snapshot.read_text(encoding="utf-8"))
    else:
        with requests.Session() as session:
            packages = fetch_packages(session)
        if args.save_snapshot:
            args.save_snapshot.write_text(json.dumps(packages), encoding="utf-8")

    records = merge(packages, base_city_list)
    args.output.write_text(render(records), encoding="utf-8")
    print(
        f"{len(records)} resources, {sum(bool(r.get('latest')) for r in records)} latest"
    )


if __name__ == "__main__":
    main()
