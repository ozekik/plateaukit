from abc import ABC, abstractmethod

from geopandas import GeoDataFrame
from shapely import box


class BaseLayer(ABC):
    """The BaseLayer class."""

    name: str | None

    @abstractmethod
    def get_area(self, bbox: list[float] | None = None) -> "BaseLayer":
        pass


class GeoDataFrameLayer(BaseLayer):
    """The GeoDataFrameLayer class."""

    gdf: GeoDataFrame

    def __init__(self, gdf: GeoDataFrame, *, name: str | None = None) -> None:
        self.gdf = gdf
        self.name = name

    def __repr__(self) -> str:
        return "GeoDataFrameLayer()"

    def get_area(self, bbox: list[float] | None = None):
        if not bbox:
            return GeoDataFrameLayer(self.gdf)
        return self.intersecting(box(*bbox))

    def intersecting(self, geometry):
        # Use positional indices so duplicate labels and source row order survive.
        rows = self.gdf.sindex.query(geometry, predicate="intersects", sort=True)
        return GeoDataFrameLayer(self.gdf.iloc[rows])
