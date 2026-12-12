import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from plateaukit import Dataset, load_dataset
from plateaukit.cli.cli import cli
from plateaukit.config import Config


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr("plateaukit.config.user_config_dir", lambda name: str(tmp_path))
    monkeypatch.setattr(
        Config.__private_attributes__["_data_dir"], "default", str(tmp_path / "data")
    )


def invoke(*args):
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 0, result.output + repr(result.exception)
    return result.output


def test_cli():
    assert "taiji" in invoke("list")
    invoke("config")
    invoke("info", "plateau-28225-asago-shi-2022")


@pytest.mark.parametrize("suffix,number", [(".v2", 2), (".v3", 4), ("", 5)])
def test_roundtrip(tmp_path, suffix, number):
    (archive,) = Path(__file__).with_name("fixtures").glob(f"*_{number}_op.zip")
    key = "plateau-30422-taiji-cho-2021" + suffix
    invoke("install", key, "--force", "--local", str(archive))
    invoke("info", key)
    invoke("prebuild", key, "-t", "bldg")
    dataset = load_dataset(key)
    assert isinstance(dataset, Dataset)
    frame = dataset.load_gdf()["bldg"]
    assert not frame.empty and frame.crs
    for fmt in ("geojson", "cityjson"):
        path = tmp_path / (fmt + ".json")
        args = ["export-" + fmt, "--dataset", key, str(path)]
        invoke(*args)
        data = json.loads(path.read_text(encoding="utf8"))
        if fmt == "geojson":
            assert data["type"] == "FeatureCollection"
            assert data["features"][0]["geometry"]["coordinates"]
            count = len(data["features"])
        else:
            assert data["type"] == "CityJSON"
            assert data["vertices"]
            count = len(data["CityObjects"])
        assert count > 0
        invoke(*args, "--seq")
        with path.open(encoding="utf8") as f:
            rows = [json.loads(line) for line in f]
        assert len(rows) == count + int(fmt == "cityjson")
