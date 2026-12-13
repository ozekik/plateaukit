from __future__ import annotations

from collections.abc import Sequence
from os import PathLike
from typing import TYPE_CHECKING, Literal

from plateaukit.config import Config

if TYPE_CHECKING:
    import geopandas as gpd


class Dataset:
    """The Dataset class.

    Attributes:
        dataset_id: Dataset ID.
        gdf: The GeoDataFrame of the dataset.
        object_types: CityGML object types to include in the dataset.
    """

    dataset_id: str
    gdf: gpd.GeoDataFrame | None
    object_types: list[str] | None

    def __init__(self, dataset_id: str, *, object_types: list[str] | None = None):
        """Initialize a dataset.

        Args:
            dataset_id: Dataset ID
            object_types: CityGML object types to include in the dataset.
        """

        self.dataset_id = dataset_id
        self.gdf = None
        self.object_types = object_types

        self._gdf_cache: dict[
            tuple[str, tuple[str, ...]], dict[str, gpd.GeoDataFrame]
        ] = {}

    def __repr__(self):
        return f"Dataset({self.dataset_id})"

    def load_gdf(self, format: Literal["parquet", "gpkg"] = "parquet"):
        """Load the GeoDataFrame from the prebuilt dataset."""

        key = format, tuple(self.object_types or ())
        if key not in self._gdf_cache:
            from ._storage import read_layers

            self._gdf_cache[key] = read_layers(
                Config().datasets[self.dataset_id], format, self.object_types
            )
        return self._gdf_cache[key]

    @property
    def terrain(self):
        """Read the entire prebuilt terrain, independently of building layers."""
        return self.get_terrain()

    def get_terrain(self, bbox=None):
        """Read prebuilt terrain, optionally clipped to a WGS84 bounding box."""
        from ._storage import read_terrain

        record = Config().datasets.get(self.dataset_id, {})
        return read_terrain(record, self.dataset_id, bbox)

    def get_area(self):
        """Get the entire area of the dataset."""

        from ._area import get_area

        return get_area(self)

    def area_from_bbox(self, bbox: list[float] | None = None):
        """Get the specified area from the dataset.

        Args:
            bbox: Bounding box of the area of interest.
                   If not specified, the area of the entire dataset will be returned.
        """

        from ._area import area_from_bbox

        return area_from_bbox(self, bbox)

    def area_from_polygons(self, polygons: list[gpd.GeoDataFrame]):
        """Get an area from the dataset by polygons.

        Args:
            polygon: Polygon of the area of interest.
        """

        from ._area import area_from_polygons

        return area_from_polygons(self, polygons)

    def area_from_points(
        self, points: list[Sequence[float]], size: list[float] = [1000, 1000]
    ):
        """Get an area from the dataset by points.

        Args:
            points: List of points of the area of interest.
            size: Size of the area of interest in meters.
        """

        from ._area import area_from_points

        return area_from_points(self, points, size=size)

    def area_from_address(self, address: str, size: list[float] = [1000, 1000]):
        """Get an area from the dataset by an address.

        Args:
            address: Address of the area of interest.
            size: Size of the area of interest in meters.
        """

        from ._area import area_from_address

        return area_from_address(self, address, size=size)

    def area_from_postcode(self, postcode: str):
        """Get an area from the dataset by a postcode.

        Args:
            postcode: Postal code of the area of interest.
        """

        from ._area import area_from_postcode

        return area_from_postcode(self, postcode)

    def area_from_landmark(self, landmark: str, min_size: list[float] = [1000, 1000]):
        """Get an area from the dataset by a landmark.

        Args:
            landmark: Landmark of the area of interest.
        """

        from ._area import area_from_landmark

        return area_from_landmark(self, landmark, min_size=min_size)

    def to_geojson(
        self,
        outfile: str | PathLike,
        *,
        altitude: bool = True,
        types: list[str] = ["bldg"],
        object_types=None,
        include_object_type: bool = True,
        ground: bool = False,
        seq: bool = False,
        split: int = 1,
        selection: list[str] | None = None,
        target_epsg: int | None = None,
        progress_messages: dict | None = None,
        strict: bool = False,
        # types: list[str] = ["bldg"],
        # altitude: bool = True,
        # include_type: bool = False,
        # seq=False,
        # split: int = 1,
    ):
        """Export GeoJSON from PLATEAU datasets.

        Args:
            outfile: Output file path.
            types: CityGML object types to include.
            split: Split the output into specified number of files.
            **kwargs: Keyword arguments for the generator.
        """

        from ._to_geojson import to_geojson

        return to_geojson(
            self,
            outfile,
            altitude=altitude,
            types=types,
            object_types=object_types,
            include_object_type=include_object_type,
            ground=ground,
            seq=seq,
            split=split,
            selection=selection,
            target_epsg=target_epsg,
            progress_messages=progress_messages,
            strict=strict,
            # altitude=altitude,
            # include_type=include_type,
            # seq=seq,
            # split=split,
        )

    def dem_to_geojson(
        self,
        outfile: str | PathLike,
        *,
        seq: bool = False,
        split: int = 1,
        selection: list[str] | None = None,
        target_epsg: int | None = 4326,
        target_reduction: float | None = None,
        progress_messages: dict | None = None,
        strict: bool = False,
    ):
        """Export GeoJSON from PLATEAU dataset DEMs.

        Args:
            outfile: Output file path.
            split: Split the output into specified number of files.
            **kwargs: Keyword arguments for the generator.
        """

        from ._to_geojson import dem_to_geojson

        return dem_to_geojson(
            self,
            outfile,
            seq=seq,
            split=split,
            selection=selection,
            target_epsg=target_epsg,
            target_reduction=target_reduction,
            progress_messages=progress_messages,
            strict=strict,
        )

    def to_cityjson(
        self,
        outfile: str | PathLike,
        *,
        types: list[str] = ["bldg"],
        object_types=None,
        lod_mode: Literal["highest", "all", "values"] = "highest",
        lod_values: list[str] | None = None,
        ground: bool = False,
        seq: bool = False,
        split: int = 1,
        selection: list[str] | None = None,
        target_epsg: int | None = None,
        progress_messages: dict | None = None,
        strict: bool = False,
        **kwargs,
    ):
        """Export CityJSON from PLATEAU datasets.

        Args:
            outfile: Output file path.
            types: CityGML feature types.
            split: Split the output into specified number of files.
            seq: Export CityJSONSeq.
            **kwargs: Keyword arguments for the generator.
        """

        from ._to_cityjson import to_cityjson

        return to_cityjson(
            self,
            outfile,
            types=types,
            object_types=object_types,
            lod_mode=lod_mode,
            lod_values=lod_values,
            ground=ground,
            seq=seq,
            split=split,
            selection=selection,
            target_epsg=target_epsg,
            progress_messages=progress_messages,
            strict=strict,
            **kwargs,
        )


def load_dataset(dataset_id: str, object_types: list[str] | None = None) -> Dataset:
    """Load a dataset.

    Args:
        dataset_id: Dataset ID.
        object_types: CityGML object types to include in the dataset. If not specified, all object types will be included.

    Returns:
        Dataset: Dataset object.
    """
    # TODO: Raise error if dataset_id is not in local datasets and not a cloud dataset

    return Dataset(dataset_id, object_types=object_types)
