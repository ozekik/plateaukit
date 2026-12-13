import sys
from collections.abc import Sequence

import geopandas as gpd
from shapely import union_all

from plateaukit import defaults
from plateaukit.core.area import Area, GeoDataFrameLayer


def _area(
    dataset, layers, missing="No prebuilt layers match the requested object types"
):
    if not layers:
        raise RuntimeError(missing)
    area = Area(layers, base_layer_name="bldg")
    area._datasets = [dataset.dataset_id]
    return area


def _local_frames(dataset, bbox=None):
    if dataset.dataset_id.endswith(".cloud"):
        raise Exception("Not supported for cloud datasets")

    frames = None
    key = "parquet", tuple(dataset.object_types or ())
    if bbox and key not in dataset._gdf_cache:
        from ._dataset import Config, Dataset
        from ._storage import read_candidates

        # Custom data loaders take precedence over the local registry.
        if getattr(dataset.load_gdf, "__func__", None) is Dataset.load_gdf:
            record = Config().datasets.get(dataset.dataset_id, {})
            frames = read_candidates(record, dataset.object_types, bbox)
    if frames is None:
        frames = dataset.load_gdf()
    for name, frame in frames.items():
        if dataset.object_types is None or name in dataset.object_types:
            yield name, frame


def get_area(self):
    layers = {name: GeoDataFrameLayer(frame) for name, frame in _local_frames(self)}
    return _area(self, layers)


def _cloud_layer(dataset_id, bbox):
    if "pyodide" in sys.modules:
        try:
            import pyodide_http

            pyodide_http.patch_all()
        except ImportError:
            pass

    remote = defaults.cloud_base_url + dataset_id.replace(".cloud", ".fgb")
    bounds = tuple(bbox) if bbox else None
    try:
        from pyogrio import read_dataframe
    except ImportError:
        import flatgeobuf

        features = flatgeobuf.load_http(remote, bbox=bounds)
        frame = gpd.GeoDataFrame.from_features(features)
    else:
        frame = read_dataframe(remote, bbox=bounds)
    return GeoDataFrameLayer(frame)


def area_from_bbox(self, bbox: list[float] | None = None):
    if self.dataset_id.endswith(".cloud"):
        layers = {"bldg": _cloud_layer(self.dataset_id, bbox)}
    else:
        layers = {
            name: GeoDataFrameLayer(frame).get_area(bbox)
            for name, frame in _local_frames(self, bbox)
        }
    area = _area(self, layers)
    area._terrain_bbox = tuple(bbox) if bbox else None
    return area


def area_from_polygons(self, polygons: list[gpd.GeoDataFrame]):
    if isinstance(polygons, list):
        # A list of frames is the public API. Scalar Shapely geometries are
        # also accepted for callers using the historical predicate directly.
        polygons = union_all(
            [
                geom
                for value in polygons
                for geom in (
                    value.geometry if isinstance(value, gpd.GeoDataFrame) else [value]
                )
            ]
        )
    elif isinstance(polygons, gpd.GeoDataFrame):
        polygons = union_all(polygons.geometry)
    bounds = (
        None
        if isinstance(polygons, gpd.GeoSeries) or polygons.is_empty
        else polygons.bounds
    )
    layers = {
        name: (
            GeoDataFrameLayer(frame[frame.geometry.intersects(polygons)])
            if isinstance(polygons, gpd.GeoSeries)
            else GeoDataFrameLayer(frame).intersecting(polygons)
        )
        for name, frame in _local_frames(self, bounds)
    }
    area = _area(self, layers)
    # The terrain query is rectangular, not a polygon mask.
    area._terrain_bbox = tuple(bounds) if bounds else ()
    return area


def area_from_points(
    self, points: list[Sequence[float]], size: list[float] = [1000, 1000]
):
    """Get an area from the dataset by points.

    Args:
        points: List of points of the area of interest.
        size: Size of the area of interest in meters.
    """

    from plateaukit import geocoding

    bbox = geocoding._get_bbox(points)
    bbox = geocoding._pad_bbox(bbox, size)

    return self.area_from_bbox(bbox)


def area_from_address(self, address: str, size: list[float] = [1000, 1000]):
    """Get an area from the dataset by an address.

    Args:
        address: Address of the area of interest.
        size: Size of the area of interest in meters.
    """

    from plateaukit import geocoding

    bbox = geocoding.bbox_from_address(address, min_size=size)

    return self.area_from_bbox(bbox)


def area_from_postcode(self, postcode: str):
    """Get an area from the dataset by a postcode.

    Args:
        postcode: Postal code of the area of interest.
    """

    from plateaukit import geocoding

    bbox = geocoding.bbox_from_postcode(postcode)

    return self.area_from_bbox(bbox)


def area_from_landmark(self, landmark: str, min_size: list[float] = [1000, 1000]):
    """Get an area from the dataset by a landmark.

    Args:
        landmark: Landmark of the area of interest.
    """
    from plateaukit import geocoding

    bbox = geocoding.bbox_from_landmark(landmark, min_size=min_size)

    return self.area_from_bbox(bbox)
