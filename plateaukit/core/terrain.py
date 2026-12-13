"""Surface queries on PLATEAU's prebuilt triangular terrain meshes."""

import math

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import Point, Polygon, box


def _bounds(bbox):
    west, south, east, north = map(float, bbox)
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Expected a finite (west, south, east, north) lon/lat bbox")
    return west, south, east, north


def _height(triangle, x, y):
    """Interpolate on the original plane, including new vertices created by clipping."""
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = triangle.exterior.coords[:3]
    dx, dy = x - ax, y - ay
    ux, uy = bx - ax, by - ay
    vx, vy = cx - ax, cy - ay
    det = ux * vy - vx * uy
    return (
        az + ((dx * vy - vx * dy) * (bz - az) + (ux * dy - dx * uy) * (cz - az)) / det
    )


class Terrain:
    """A TIN with longitude/latitude XY and unmodified source heights in metres.

    A legacy GeoJSON round trip may have labelled the data EPSG:4979. That
    label does not establish an ellipsoidal vertical datum. Use only the
    horizontal CRS; never silently convert or offset heights.
    """

    def __init__(self, gdf: gpd.GeoDataFrame, *, dataset_id=None):
        if gdf.crs is None or gdf.crs.to_2d().to_epsg() != 4326:
            raise ValueError("Terrain requires WGS84 longitude/latitude coordinates")
        geometry = gdf.geometry.array
        valid = (
            (shapely.get_type_id(geometry) == shapely.GeometryType.POLYGON)
            & (shapely.get_num_coordinates(geometry) == 4)
            & (shapely.area(geometry) > 0)
            & shapely.has_z(geometry)
        )
        if not valid.all():
            raise ValueError("Terrain requires non-degenerate XYZ triangles")
        coords = shapely.get_coordinates(geometry, include_z=True)
        if not np.isfinite(coords).all():
            raise ValueError("Terrain contains non-finite coordinates")
        self.gdf = gdf.set_crs(4326, allow_override=True)
        self.dataset_id = dataset_id

    def elevation_at(self, lon: float, lat: float) -> float:
        """Return interpolated Z in metres or NaN outside the mesh or in a gap."""
        if not (math.isfinite(lon) and math.isfinite(lat)):
            return math.nan
        rows = self.gdf.sindex.query(Point(lon, lat), predicate="intersects", sort=True)
        if not len(rows):
            return math.nan
        return _height(self.gdf.geometry.iloc[rows[0]], lon, lat)

    def elevations_at(self, points):
        """Return one source height per (longitude, latitude) pair, in order."""
        return np.array([self.elevation_at(x, y) for x, y in points], dtype=float)

    def clip(self, bbox):
        """Clip triangles to a lon/lat rectangle, retaining the original Z plane."""
        rectangle = box(*_bounds(bbox))
        rows = self.gdf.sindex.query(rectangle, predicate="intersects", sort=True)
        candidates = self.gdf.iloc[rows]
        inside = shapely.covers(rectangle, candidates.geometry.array)
        if inside.all():
            return Terrain(candidates, dataset_id=self.dataset_id)
        indices, triangles = [], []
        for row, (triangle, keep) in enumerate(zip(candidates.geometry, inside)):
            if keep:
                indices.append(row)
                triangles.append(triangle)
                continue
            clipped = triangle.intersection(rectangle)
            if not clipped.area:
                continue
            # Triangle/rectangle intersections are convex. A fan is sufficient.
            vertices = [
                (x, y, _height(triangle, x, y))
                for x, y, *_ in clipped.exterior.coords[:-1]
            ]
            for a, b in zip(vertices[1:], vertices[2:]):
                part = Polygon([vertices[0], a, b])
                if part.area:
                    indices.append(row)
                    triangles.append(part)
        frame = candidates.iloc[indices].copy()
        frame.geometry = triangles
        return Terrain(frame, dataset_id=self.dataset_id)

    def show(self, *, mode="virtual", theme="light"):
        """Display just the terrain in CityView."""
        from plateaukit.core.widgets.cityview_widget import show_terrain

        return show_terrain(self, mode=mode, theme=theme)
