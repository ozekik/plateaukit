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
