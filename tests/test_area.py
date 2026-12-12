import json
from io import StringIO
from types import SimpleNamespace

import geopandas as gpd
import pytest
from shapely.geometry import Point, box

from plateaukit import Dataset
from plateaukit.core.area import Area, GeoDataFrameLayer
from plateaukit.core.dataset import _dataset
from plateaukit.prebuild._cityobjectsdb import _write_cityobjects


def layer(name):
    frame = gpd.GeoDataFrame({"gmlId": [name]}, geometry=[Point(135, 34)], crs=4326)
    return GeoDataFrameLayer(frame)


@pytest.fixture
def registry(monkeypatch):
    config = SimpleNamespace(datasets={"one": {}, "two": {}})
    monkeypatch.setattr(_dataset, "Config", lambda: config)
    monkeypatch.setattr("plateaukit.core.area._export.Config", lambda: config)
    return config.datasets


def test_nonbuilding_geojson_and_notebook(tmp_path):
    area = Area({"tran": layer("road")})
    assert area.base_layer_name == "tran"
    assert not list(area.buildings)
    assert json.loads(area.to_geojson())["features"][0]["properties"]["gmlId"] == "road"
    stream = StringIO()
    area.to_geojson(stream, seq=True)
    assert json.load(stream)["type"] == "Feature"
    area.to_geojson(tmp_path / "area.json")
    assert (
        json.loads((tmp_path / "area.json").read_text())["type"] == "FeatureCollection"
    )


@pytest.mark.parametrize("seq", [False, True])
def test_empty_selection_no_source_read(tmp_path, seq):
    area = Area({"tran": layer("road")})
    area._datasets = ["one"]
    path = tmp_path / "area.json"
    area.to_cityjson(path, types=[], seq=seq)
    result = json.loads(path.read_text())
    assert result["vertices"] == []
    if not seq:
        assert result["CityObjects"] == {}
    stream = StringIO()
    area.get_area([0, 0, 1, 1]).to_cityjson(stream, seq=seq)
    assert json.load(stream) == result


def test_cached_subsets_multiple_sources(tmp_path, registry):
    area = Area({"tran": layer("one"), "bldg": layer("building"), "brid": layer("two")})
    area._datasets = ["one", "two"]
    for key in area._datasets:
        path = tmp_path / (key + ".parquet")
        registry[key]["cityobjects"] = str(path)
        _write_cityobjects(
            [(key, json.dumps({"id": key})), ("building", '{"id":"building"}')], path
        )
    stream = StringIO()
    area.to_cityjson(stream, types=["tran", "brid"], seq=True)
    header, road, bridge = map(json.loads, stream.readlines())
    assert header["type"] == "CityJSON"
    assert [road["id"], bridge["id"]] == ["one", "two"]


@pytest.mark.parametrize("seq", [False, True])
def test_direct_multi_dataset(monkeypatch, registry, seq):
    def export(self, path, **kwargs):
        assert kwargs["types"] == ["tran", "brid"]
        assert kwargs["selection"] == ["one", "two"]
        assert kwargs["strict"] and kwargs["ground"]
        part = {
            "vertices": [[0, 0, 0]],
            "CityObjects": {self.dataset_id: {"geometry": [{"boundaries": [[[0]]]}]}},
        }
        path.write_text(
            ('{"type":"CityJSON"}\n' if seq else "") + json.dumps(part) + "\n",
            encoding="utf-8",
        )

    monkeypatch.setattr(Dataset, "to_cityjson", export)
    area = Area({"tran": layer("one"), "bldg": layer("building"), "brid": layer("two")})
    area._datasets = ["one", "two"]
    stream = StringIO()
    area.to_cityjson(stream, types=["tran", "brid"], ground=True, strict=True, seq=seq)
    if seq:
        header, one, two = map(json.loads, stream.readlines())
        assert header["type"] == "CityJSON"
        assert "one" in one["CityObjects"] and "two" in two["CityObjects"]
    else:
        document = json.load(stream)
        assert len(document["vertices"]) == 2
        assert document["CityObjects"]["two"]["geometry"][0]["boundaries"] == [[[1]]]


def test_geoparquet_pushdown_and_exact_refinement(tmp_path, registry, monkeypatch):
    path = tmp_path / "city.parquet"
    frame = gpd.GeoDataFrame(
        {"gmlId": ["left", "right", "hole"]},
        index=[1, 2, 3],
        geometry=[
            Point(1, 1),
            Point(7, 7),
            box(0, 0, 10, 10).difference(box(0.1, 0.1, 9, 9)),
        ],
        crs=4326,
    )
    frame.to_parquet(path, index=True, row_group_size=1, write_covering_bbox=True)
    registry["one"]["parquet"] = {"tran": str(path)}
    ds = Dataset("one")
    original = gpd.read_parquet
    calls = []

    def read(*args, **kwargs):
        calls.append(kwargs.get("bbox"))
        return original(*args, **kwargs)

    monkeypatch.setattr(gpd, "read_parquet", read)
    result = ds.area_from_bbox([0.5, 0.5, 2, 2])
    assert list(result.gdf.gmlId) == ["left"]
    assert list(result.gdf.index) == [1]
    assert ds.area_from_polygons([box(6, 6, 8, 8)]).gdf.gmlId.tolist() == ["right"]
    assert ds.area_from_bbox([14, 14, 15, 15]).gdf.empty
    assert ds.get_area().gdf.gmlId.tolist() == ["left", "right", "hole"]
    ds.area_from_bbox([1, 1, 2, 2])
    assert calls == [(0.5, 0.5, 2, 2), (6, 6, 8, 8), (14, 14, 15, 15), None]


def test_missing_prebuild_guidance(registry):
    with pytest.raises(RuntimeError, match="plateaukit install"):
        Dataset("one").get_area()
    registry["one"]["citygml"] = "source.zip"
    with pytest.raises(RuntimeError, match="plateaukit prebuild"):
        Dataset("one").get_area()


def test_notebook_layer_summary():
    from plateaukit.core.area._display import _view

    area = Area({"<road>": layer("a")})
    html = area._repr_html_()
    assert "&lt;road&gt;" in html and "<road>" not in html and "4326" in html
    with pytest.raises(ValueError, match="empty area"):
        _view(area.gdf.iloc[:0])
