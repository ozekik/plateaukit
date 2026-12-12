import sys
from types import SimpleNamespace

import geopandas as gpd
import pytest
from shapely.geometry import Point

from plateaukit import Dataset
from plateaukit.core.dataset import _dataset
from plateaukit.prebuild import prebuild


@pytest.fixture
def registry(tmp_path, monkeypatch):
    record = {}
    saves = []
    config = SimpleNamespace(
        datasets={"city": record},
        data_dir=str(tmp_path),
        save=lambda: saves.append(record.copy()),
    )
    monkeypatch.setattr(_dataset, "Config", lambda: config)
    monkeypatch.setattr("plateaukit.prebuild.Config", lambda: config)
    return record, saves


@pytest.fixture
def frame():
    return gpd.GeoDataFrame(
        {"gmlId": ["a", "b"]},
        geometry=[Point(135, 34), Point(136, 35)],
        crs=4326,
    )


def test_cache_by_format_and_layers(tmp_path, registry, frame):
    record, _ = registry
    ds = Dataset("city")
    with pytest.raises(RuntimeError, match="Missing a prebuilt dataset"):
        ds.load_gdf()

    path = tmp_path / "city.parquet"
    frame.to_parquet(path)
    record["parquet"] = str(path)
    loaded = ds.load_gdf()
    assert loaded is ds.load_gdf()
    assert loaded["bldg"].equals(frame)

    frame.iloc[:1].to_file(tmp_path / "city.gpkg")
    record["gpkg"] = str(tmp_path / "city.gpkg")
    assert len(ds.load_gdf("gpkg")["bldg"]) == 1
    with pytest.raises(ValueError, match="Invalid format"):
        ds.load_gdf("unknown")
    del record["parquet"]
    assert len(Dataset("city").load_gdf()["bldg"]) == 1

    record["parquet"] = {"bldg": str(path), "tran": "not-loaded.parquet"}
    ds.object_types = ["bldg"]
    assert list(ds.load_gdf()) == ["bldg"]


@pytest.mark.parametrize("format", ["gpkg", "parquet"])
def test_prebuild_registry(registry, frame, monkeypatch, format):
    record, saves = registry

    def generate(self, outfile, **kwargs):
        for index in range(len(frame)):
            part = outfile.with_stem(f"{outfile.stem}.{index + 1}")
            frame.iloc[[index]].to_file(part, driver="GeoJSONSeq")
        outfile.touch()

    monkeypatch.setattr(Dataset, "to_geojson", generate)
    prebuild("city", format=format, prebuild_cityobjects=False, split=2)
    assert saves == [{format: record[format]}]
    loaded = Dataset("city").load_gdf(format)["bldg"].sort_values("gmlId")
    assert list(loaded.longitude) == pytest.approx([135, 136])
    assert list(loaded.latitude) == pytest.approx([34, 35])


def test_failed_generation_not_registered(registry, monkeypatch):
    record, saves = registry
    monkeypatch.setattr(Dataset, "to_geojson", lambda *args, **kwargs: None)
    with pytest.raises(RuntimeError, match="Data is empty"):
        prebuild("city", prebuild_cityobjects=False)
    assert not saves and not record


def test_area_queries_without_notebook(monkeypatch, frame):
    ds = Dataset("city")
    monkeypatch.setattr(ds, "load_gdf", lambda: {"bldg": frame})
    for package in ("ipydeck", "pydeck", "langchain", "cityview"):
        monkeypatch.setitem(sys.modules, package, None)
    area = ds.get_area()
    assert area.get_centroid() == [135.5, 34.5]
    assert list(ds.area_from_bbox([134, 33, 135.5, 34.5]).gdf.gmlId) == ["a"]
    assert ds.area_from_bbox([1, 1, 2, 2]).gdf.empty
    assert area._datasets == ["city"]
    llm = object()
    area.set_llm(llm)
    assert area.llm is llm
    with pytest.raises(ValueError, match="Unknown renderer"):
        area.show("unknown")


def test_prebuild_cityobjects(tmp_path):
    from plateaukit.prebuild._cityobjectsdb import _cityobjects

    for name in ("city.bldg.city.1.jsonl", "city.tran.city.jsonl"):
        (tmp_path / name).write_text(
            '{}\n{"CityObjects":{"家":{},"道":{}}}\n', encoding="utf-8"
        )
    records = list(_cityobjects(tmp_path, ["bldg", "tran"]))
    assert [key for key, _ in records] == ["家", "道", "家", "道"]


def test_prebuild_dem(tmp_path):
    from shapely.geometry import MultiPolygon, box

    from plateaukit.prebuild._storage import write_layer

    shape = MultiPolygon([box(1, 2, 3, 4), box(5, 6, 7, 8)])
    frame = gpd.GeoDataFrame(
        {"gmlId": ["a"], "type": ["ReliefFeature"]}, geometry=[shape], crs=4326
    )
    frame.to_file(tmp_path / "city.dem.geojsonl", driver="GeoJSONSeq")
    path = tmp_path / "city.dem.parquet"
    write_layer(tmp_path, "dem", path)
    loaded = gpd.read_parquet(path)
    assert list(loaded.geom_type) == ["Polygon", "Polygon"]
    assert set(loaded.columns) == {"geometry"}


def test_deck_renderers(frame):
    from plateaukit.core.area import Area, GeoDataFrameLayer

    area = Area(GeoDataFrameLayer(frame))
    for deck in (area.pydeck(0.5), area.ipydeck(0.5)):
        assert deck.initial_view_state.pitch == 45
        assert len(deck.layers) == 1


def test_bbox_and_polygons_retain_order_and_indices(monkeypatch, frame):
    from shapely.geometry import box

    ds = Dataset("city")
    frame.index = [9, 9]
    monkeypatch.setattr(ds, "load_gdf", lambda: {"bldg": frame})
    first = box(134, 33, 135, 34)
    both = box(134, 33, 137, 36)
    assert ds.area_from_bbox(list(both.bounds)).gdf.equals(frame)
    assert ds.area_from_polygons(first).gdf.equals(frame.iloc[:1])
    polygons = [gpd.GeoDataFrame(geometry=[poly], crs=4326) for poly in (both, first)]
    assert ds.area_from_polygons(polygons).gdf.equals(frame)
    assert ds.area_from_polygons([]).gdf.empty


@pytest.mark.parametrize("legacy", [False, True])
def test_cityjson_query(tmp_path, registry, frame, monkeypatch, legacy):
    import json
    from io import StringIO

    import pandas as pd

    from plateaukit.prebuild._cityobjectsdb import _write_cityobjects

    record, _ = registry
    path = tmp_path / "objects.parquet"
    record["cityobjects"] = str(path)
    records = [(str(i), "{}") for i in range(1024)] + [
        ("a", '{"id":"a"}'),
        ("b", '{"id":"b"}'),
    ]
    if legacy:
        pd.DataFrame(records, columns=["_id", "cityjson"]).to_parquet(path)
    else:
        _write_cityobjects(records, path)
    assert len(pd.read_parquet(path)) == len(records)
    ds = Dataset("city")
    monkeypatch.setattr(ds, "load_gdf", lambda: {"bldg": frame})
    monkeypatch.setattr("plateaukit.core.area._export.Config", _dataset.Config)
    area = ds.get_area()
    output = StringIO()
    area.get_area([134, 33, 135.5, 34.5]).to_cityjson(output, seq=True)
    header, feature = map(json.loads, output.readlines())
    assert header["type"] == "CityJSON"
    assert feature == {"id": "a"}

    filename = tmp_path / "empty.jsonl"
    area.get_area([1, 1, 2, 2]).to_cityjson(str(filename), seq=True)
    assert json.loads(filename.read_text())["type"] == "CityJSON"


def test_lean_import():
    import subprocess

    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, plateaukit; plateaukit.Dataset('test'); "
            "assert not {'geopandas', 'ipydeck', 'pyarrow', 'pandas', 'pydeck'} & sys.modules.keys()",
        ],
        check=True,
    )


def test_ipydeck_array_properties(frame):
    import numpy as np

    from plateaukit.core.area import Area, GeoDataFrameLayer

    frame["buildingId"] = ["a", "b"]
    frame["color"] = [np.array([10, 20, 30]), None]
    area = Area(GeoDataFrameLayer(frame))
    widget = area.show(renderer="ipydeck")
    interactive = widget.children[0]
    for deck in (interactive, area.ipydeck()):
        features = deck.layers[0].data["features"]
        assert features[0]["properties"]["color"] == [10, 20, 30]
        assert features[1]["properties"]["color"] is None

    interactive.click = interactive.layers[0].data["features"][0]
    selected = interactive.layers[0].data["features"][0]["properties"]
    assert selected["fill_color"] == [255, 0, 0]
    assert selected["color"] == [10, 20, 30]
    assert isinstance(area.gdf.at[0, "color"], np.ndarray)
