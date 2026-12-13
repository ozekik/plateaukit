import math
from types import SimpleNamespace
from zipfile import ZipFile

import geopandas as gpd
import numpy as np
import pyarrow.parquet as pq
import pytest
from shapely.geometry import Point, Polygon, box

from plateaukit import Dataset, load_dataset
from plateaukit.core.dataset import _dataset
from plateaukit.core.terrain import Terrain
from plateaukit.prebuild import _dem, prebuild


@pytest.fixture
def frame():
    # z = 2*x + 3*y - 1, with a shared diagonal.
    a, b, c, d = (0, 0, -1), (2, 0, 3), (2, 2, 9), (0, 2, 5)
    return gpd.GeoDataFrame(
        {"part": [1, 2]}, geometry=[Polygon([a, b, c]), Polygon([c, d, a])], crs=4979
    )


@pytest.fixture
def registry(tmp_path, monkeypatch):
    record = {}
    config = SimpleNamespace(
        datasets={"city": record}, data_dir=str(tmp_path), save=lambda: None
    )
    monkeypatch.setattr(_dataset, "Config", lambda: config)
    monkeypatch.setattr("plateaukit.prebuild.Config", lambda: config)
    return record


def test_interpolate_and_clip(frame):
    terrain = Terrain(frame, dataset_id="city")
    assert terrain.gdf.crs.to_epsg() == 4326
    assert frame.crs.to_epsg() == 4979
    assert terrain.elevation_at(0, 0) == -1
    assert terrain.elevation_at(1, 1) == 4
    assert terrain.elevations_at([(1, 0.5), (0.5, 1)]) == pytest.approx([2.5, 3])
    assert math.isnan(terrain.elevation_at(3, 2))
    assert math.isnan(terrain.elevation_at(np.nan, 0))
    assert math.isnan(Terrain(frame.iloc[:1]).elevation_at(0.1, 1.9))
    cut = terrain.clip([0.5, 0.25, 1.5, 1.75])
    assert cut.dataset_id == "city"
    assert set(cut.gdf.part) == {1, 2}
    assert sum(t.area for t in cut.gdf.geometry) == pytest.approx(1.5)
    assert cut.gdf.total_bounds == pytest.approx([0.5, 0.25, 1.5, 1.75])
    for triangle in cut.gdf.geometry:
        assert len(triangle.exterior.coords) == 4
        for x, y, z in triangle.exterior.coords:
            assert z == pytest.approx(2 * x + 3 * y - 1)
    assert math.isnan(cut.elevation_at(1, 0.2))
    for bbox in ([2, 0, 3, 1], [3, 3, 4, 4]):
        empty = cut.clip(bbox)
        assert empty.gdf.empty
        assert math.isnan(empty.elevation_at(0, 0))
    assert terrain.clip([2, 0, 3, 1]).gdf.empty
    with pytest.raises(ValueError, match="bbox"):
        terrain.clip([2, 0, 1, 1])


def test_invalid_inputs():
    for shape in (Point(1, 2, 3), box(0, 0, 1, 1), Polygon([(0, 0), (1, 0), (0, 1)])):
        with pytest.raises(ValueError, match="XYZ"):
            Terrain(gpd.GeoDataFrame(geometry=[shape], crs=4326))


@pytest.mark.parametrize("covered", [False, True])
def test_lazy_terrain_without_buildings(tmp_path, frame, registry, covered):
    path = tmp_path / "dem.parquet"
    frame.to_parquet(path, row_group_size=1, write_covering_bbox=covered)
    buildings = tmp_path / "bldg.parquet"
    gpd.GeoDataFrame(geometry=[Point(0, 0)], crs=4326).to_parquet(buildings)
    registry["parquet"] = {"bldg": str(buildings)}
    dataset = load_dataset("city")
    area = dataset.area_from_bbox([0.2, 0.2, 0.8, 0.8])
    assert area.gdf.empty
    with pytest.raises(RuntimeError, match="prebuild city -t dem"):
        _ = area.terrain
    registry["dem"] = str(path)
    assert area.terrain is area.terrain
    assert area.terrain.elevation_at(0.5, 0.5) == pytest.approx(1.5)
    assert math.isnan(area.terrain.elevation_at(1, 1))
    sub = area.get_area([0.3, 0.3, 1.1, 1.1])
    assert sub.terrain.gdf.total_bounds == pytest.approx([0.3, 0.3, 0.8, 0.8])
    del registry["parquet"]
    assert len(Dataset("city").terrain.gdf) == 2
    assert dataset.get_terrain([4, 4, 5, 5]).gdf.empty


def _dem_zip(path, *, broken=False):
    def triangle(coords):
        return (
            "<gml:Triangle><gml:exterior><gml:LinearRing>"
            f"<gml:posList>{coords}</gml:posList>"
            "</gml:LinearRing></gml:exterior></gml:Triangle>"
        )

    first = triangle("35 139 2 35 140 4 36 139 5 35 139 2")
    second = triangle(
        "35 140 4" if broken else "35 140 4 36 140 7 36 139 5 35 140 4"
    )
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "udx/dem/tile.gml",
            f"""
            <CityModel xmlns:gml="http://www.opengis.net/gml"
                       xmlns:dem="http://www.opengis.net/citygml/relief/2.0">
              <gml:boundedBy>
                <gml:Envelope srsName="http://www.opengis.net/def/crs/EPSG/0/6697"
                              srsDimension="3"/>
              </gml:boundedBy>
              <dem:tin><gml:TriangulatedSurface><gml:trianglePatches>
                {first}{second}
              </gml:trianglePatches></gml:TriangulatedSurface></dem:tin>
            </CityModel>
            """,
        )


def test_dem_only_prebuild_keeps_existing_products(registry, tmp_path, monkeypatch):
    source = tmp_path / "city.zip"
    _dem_zip(source)
    monkeypatch.setattr(_dem, "_BATCH_SIZE", 1)
    objects = tmp_path / "city.cityobjects.parquet"
    objects.write_bytes(b"previous")
    registry.update(
        citygml=str(source),
        parquet={"bldg": "original.parquet"},
        cityobjects=str(objects),
    )

    prebuild("city", types=["dem"])
    assert objects.read_bytes() == b"previous"
    assert registry["parquet"] == {"bldg": "original.parquet"}
    dest = tmp_path / "city.dem.parquet"
    assert pq.read_metadata(dest).num_row_groups == 2
    terrain = Dataset("city").get_terrain([139, 35, 139.4, 35.4])
    assert terrain.elevation_at(139.2, 35.1) == pytest.approx(2.7)
    assert math.isnan(terrain.elevation_at(140, 36))

    previous = dest.read_bytes()
    _dem_zip(source, broken=True)
    with pytest.raises(ValueError, match="closed XYZ terrain triangle"):
        prebuild("city", types=["dem"])
    assert dest.read_bytes() == previous
