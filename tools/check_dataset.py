"""Exercise an official CityGML download without changing local installations."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from click.testing import CliRunner

from plateaukit import install_dataset, load_dataset
from plateaukit.cli.cli import cli
from plateaukit.config import Config
from plateaukit.prebuild import prebuild


def check(key, archive, folder):
    start = perf_counter()
    install_dataset(key, local=archive)
    info = CliRunner().invoke(cli, ["info", key])
    if info.exception:
        raise info.exception
    assert "bldg" in info.output
    dataset = load_dataset(key)
    print("info", round(perf_counter() - start, 3), flush=True)
    ids = {}
    for name in ("geojson", "cityjson"):
        ids[name] = set()
        path = folder / name
        start = perf_counter()
        getattr(dataset, "to_" + name)(path, seq=True, strict=True)
        with path.open(encoding="utf8") as stream:
            if name == "cityjson":
                assert json.loads(next(stream))["type"] == "CityJSON"
            count = 0
            for line in stream:
                item = json.loads(line)
                if name == "geojson":
                    assert item["geometry"]["type"]
                    ids[name].add(item["properties"]["gmlId"])
                else:
                    assert item["CityObjects"] and item["vertices"]
                    ids[name].update(item["CityObjects"])
                count += 1
        assert count and count == len(ids[name])
        print(name, count, round(perf_counter() - start, 3), flush=True)
    start = perf_counter()
    prebuild(key, split=2)
    frame = dataset.load_gdf()["bldg"]
    assert not frame.empty and frame.crs
    assert ids["geojson"] == ids["cityjson"] == set(frame["gmlId"])
    assert len(dataset.area_from_bbox(list(frame.total_bounds)).gdf) == len(frame)
    print("prebuild+query", len(frame), round(perf_counter() - start, 3), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset_id")
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    with (
        TemporaryDirectory() as tmp,
        patch("plateaukit.config.user_config_dir", return_value=tmp),
        patch.object(Config.__private_attributes__["_data_dir"], "default", tmp),
    ):
        check(args.dataset_id, args.archive, Path(tmp))
