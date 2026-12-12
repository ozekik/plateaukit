from unittest.mock import Mock

import pytest

from plateaukit.download.catalog import build_city_list, require_dataset
from plateaukit.download.list import base_city_list
from tools.update_catalog import HOMEPAGE, fetch_packages, merge, render


def _package(year, spec):
    return {
        "name": f"plateau-12345-sample-shi-{year}",
        "area": "東京都,東京都_サンプル市",
        "resources": [
            {"name": f"CityGML（v{spec}）", "id": f"{year}-{spec}", "url": "a.zip"},
            {"name": "3D Tiles", "id": "tiles", "url": "b.zip"},
        ],
    }


def test_latest_and_legacy_ids():
    first = _package(2024, 4)
    second = _package(2025, 5)
    previous = merge([first], [])
    packages = [first, second]
    records = merge(packages, previous)
    entries = {r["dataset_id"]: r for r in build_city_list(records)}
    assert entries[second["name"]]["latest"]
    assert not entries[first["name"]].get("latest")
    assert entries[first["name"] + ".v4"]["citygml"] == "2024-4"
    assert entries[second["name"]]["city_name"] == "東京都サンプル市"
    assert render(merge(reversed(packages), records)) == render(records)


def test_invalid_resource():
    package = _package(2025, 5)
    package["resources"][0]["name"] = "CityGML（unknown）"
    with pytest.raises(ValueError, match="Review resource"):
        merge([package], [])


def test_portal_supplements_paginated_search():
    packages = [_package(2023, 3), _package(2024, 4), _package(2025, 5)]
    session = Mock()

    def response(result):
        obj = Mock()
        obj.json.return_value = {"success": True, "result": result}
        return obj

    link = HOMEPAGE + packages[-1]["name"]
    session.get.side_effect = [
        Mock(content=f'<a href="{link}">2025</a>'.encode()),
        response({"count": 2, "results": packages[:1]}),
        response({"count": 2, "results": packages[1:2]}),
        response(packages[-1]),
    ]
    assert fetch_packages(session) == packages
    assert session.get.call_args_list[2].kwargs["params"]["start"] == 1


def test_latest_snapshot():
    assert require_dataset("plateau-27223-kadoma-shi-2025.v5")["spec"] == "5"
    assert require_dataset("plateau-27999-osaka-shi-2025.v4")["spec"] == "4"
    assert require_dataset("plateau-tokyo-takeshiba-2023.v5")["spec"] == "5"
    assert (
        require_dataset("plateau-41424-kohoku-machi-2022.v4")["citygml"]
        == require_dataset("plateau-41424-kouhoku-machi-2022.v4")["citygml"]
    )
    latest = [r["city_name"] for r in base_city_list if r.get("latest")]
    assert len(set(latest)) == len(latest)
