from itertools import islice

import pyproj

from plateaukit.readers.citygml.ir_models import IRDocument
from plateaukit.readers.citygml.reader import Readable

from .geometry import GeometryTransformer

BOUNDARIES_DEPTH_MAPPING = {
    "MultiPoint": 1,
    "MultiLineString": 2,
    "MultiSurface": 3,
    "CompositeSurface": 3,
    "Solid": 4,
    "MultiSolid": 5,
    "CompositeSolid": 5,
}


class ReprojectionTransformer(GeometryTransformer):
    def __init__(
        self,
        *,
        target_epsg: int,
    ):
        self.target_epsg = target_epsg

    def transform(self, readable: Readable):
        readable.transformers.append(self)
        return readable

    def transform_document(self, document: IRDocument):
        origin = document.metadata.epsg
        if origin == self.target_epsg:
            return document
        if getattr(self, "_origin", None) != origin:
            self.transformer = pyproj.Transformer.from_crs(origin, self.target_epsg)
            self._origin = origin

        # Combine small rings across objects to amortize the pyproj call.
        coordinates = []
        destinations = []

        def flush():
            if not coordinates:
                return
            x, y, z = zip(*coordinates)
            transformed = iter(zip(*self.transformer.transform(x, y, z)))
            for target, size in destinations:
                target.extend(islice(transformed, size))
            coordinates.clear()
            destinations.clear()

        def collect(bounds, depth):
            if depth > 1:
                return [collect(child, depth - 1) for child in bounds]
            result = []
            for start in range(0, len(bounds), 8192):
                points = bounds[start : start + 8192]
                coordinates.extend(points)
                destinations.append((result, len(points)))
                if len(coordinates) >= 8192:
                    flush()
            return result

        for obj in document.city_objects:
            for geometry in obj.geometry:
                depth = BOUNDARIES_DEPTH_MAPPING.get(geometry.type)
                if not depth:
                    raise ValueError(f"Unsupported geometry type: {geometry.type}")
                geometry.boundaries = collect(geometry.boundaries, depth)
        flush()
        document.metadata.epsg = self.target_epsg
        return document
