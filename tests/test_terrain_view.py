import json
from types import SimpleNamespace

import geopandas as gpd
import pytest
from shapely.geometry import Point, Polygon

from plateaukit.core.area import Area, GeoDataFrameLayer
from plateaukit.core.widgets._terrain import terrain_sequence
from plateaukit.core.widgets.cityview_widget import show_terrain


def sample_terrain():
    triangles = [
        Polygon([(137, 36, 8), (137, 37, 9), (138, 36, 12)]),
        Polygon([(137, 37, 9), (138, 36, 12), (138, 37, 10)]),
    ]
    return SimpleNamespace(gdf=gpd.GeoDataFrame(geometry=triangles, crs=4326))


def test_cityview_terrain_only():
    terrain = sample_terrain()
    before = terrain.gdf.copy()
    view = show_terrain(terrain)
    assert len(view.layers) == 1
    assert view.layers[0].format == "cityjsonseq"
    text = view.layers[0].data
    assert text.endswith("\n")
    header, feature = map(json.loads, text.splitlines())
    assert header["type"] == "CityJSON"
    assert feature["type"] == "CityJSONFeature"
    obj = next(iter(feature["CityObjects"].values()))
    assert obj["type"] == "TINRelief"
    mesh = obj["geometry"][0]
    assert mesh["type"] == "MultiSurface"
    assert len(mesh["boundaries"]) == 2
    assert len(feature["vertices"]) == 4
    assert [36, 137, 8] in feature["vertices"]
    for boundary in mesh["boundaries"]:
        assert len(boundary) == 1
        [(y0, x0, _), (y1, x1, _), (y2, x2, _)] = [
            feature["vertices"][i] for i in boundary[0]
        ]
        assert (x1 - x0) * (y2 - y0) > (x2 - x0) * (y1 - y0)
    assert terrain.gdf.equals(before)


def test_cityview_shared_stream_is_opt_in(monkeypatch):
    frame = gpd.GeoDataFrame({"gmlId": ["A"]}, geometry=[Point(137, 36)], crs=4326)
    area = Area({"bldg": GeoDataFrameLayer(frame), "dem": GeoDataFrameLayer(frame)})
    source = '{"type":"CityJSON"}\n{"type":"CityJSONFeature","vertices":[[36,137,15]]}\n'
    calls = []

    def export(stream, **kwargs):
        calls.append(kwargs)
        stream.write(source)
        stream.seek(0)

    monkeypatch.setattr(area, "to_cityjson", export)
    monkeypatch.setattr(
        Area, "terrain", property(lambda self: pytest.fail("unexpected DEM load")),
        raising=False,
    )
    assert area.show(renderer="cityview").layers[0].data == source
    assert calls[-1] == {"target_epsg": 4326, "seq": True}

    monkeypatch.setattr(Area, "terrain", property(lambda self: sample_terrain()))
    view = area.show(renderer="cityview", mode="map", terrain=True)
    assert view.mode == "map"
    assert len(view.layers) == 1
    assert calls[-1] == {"types": ["bldg"], "target_epsg": 4326, "seq": True}
    assert view.layers[0].data.startswith(source)
    assert len(view.layers[0].data.splitlines()) == 3


@pytest.mark.parametrize("case", ["empty", "no_z", "wrong_crs"])
def test_invalid_display_input(case):
    terrain = sample_terrain()
    if case == "empty":
        terrain.gdf = terrain.gdf.iloc[:0]
    elif case == "no_z":
        terrain.gdf = gpd.GeoDataFrame(
            geometry=[Polygon([(0, 0), (0, 1), (1, 0)])], crs=4326
        )
    else:
        terrain.gdf = terrain.gdf.to_crs(3857)
    with pytest.raises(ValueError):
        list(terrain_sequence(terrain, header=True))
