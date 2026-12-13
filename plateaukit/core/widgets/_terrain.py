import json
from itertools import islice
from math import isfinite

from shapely.geometry.polygon import orient

from plateaukit.exporters.cityjson.vertices_map import VerticesMap
from plateaukit.exporters.cityjson.writer import CityJSONWriter
from plateaukit.readers.citygml.ir_models import IRMetadata


def terrain_sequence(terrain, *, header):
    """Yield view-only CityJSONSeq lines in CityView's latitude, longitude, Z order.

    CityView 0.2 handles MultiSurface, not CompositeSurface. Keep this adapter
    separate from normal CityJSON export, which preserves native TIN geometry.
    """
    frame = terrain.gdf
    if frame.empty:
        raise ValueError("Cannot display empty terrain. Check your selection or bounds.")
    if frame.crs is None or frame.crs.to_epsg() not in (4326, 4979):
        raise ValueError("Terrain display requires WGS84 longitude/latitude coordinates.")
    if header:
        yield json.dumps(CityJSONWriter()._get_meta(IRMetadata(epsg=4326))) + "\n"

    # Bound per-feature size; avoid one object (and mesh) per triangle.
    triangles = iter(frame.geometry)
    batch_number = 0
    while batch := list(islice(triangles, 4096)):
        vertices = VerticesMap()
        boundaries = []
        for triangle in batch:
            if (
                triangle is None
                or triangle.geom_type != "Polygon"
                or triangle.is_empty
                or not triangle.has_z
                or triangle.interiors
                or len(triangle.exterior.coords) != 4
            ):
                raise ValueError("Expected terrain triangles with XYZ coordinates.")
            ring = []
            for lon, lat, z in orient(triangle, sign=1.0).exterior.coords[:-1]:
                if not all(map(isfinite, (lon, lat, z))):
                    raise ValueError("Terrain coordinates must be finite.")
                ring.append(vertices.to_index((lat, lon, z)))
            boundaries.append([ring])

        feature = {
            "type": "CityJSONFeature",
            "CityObjects": {
                f"plateaukit-terrain-{batch_number}": {
                    "type": "TINRelief",
                    "attributes": {},
                    "geometry": [
                        {"type": "MultiSurface", "lod": "1", "boundaries": boundaries}
                    ],
                }
            },
            "vertices": vertices.vertices,
        }
        yield json.dumps(feature, separators=(",", ":"), allow_nan=False) + "\n"
        batch_number += 1
