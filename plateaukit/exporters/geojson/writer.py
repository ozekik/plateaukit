from functools import lru_cache
from typing import Any

from geojson import (
    Feature,
    FeatureCollection,
    GeometryCollection,
    MultiLineString,
    MultiPoint,
    Polygon,
)
from pyproj import CRS

from plateaukit.readers.citygml.ir_models import IRDocument
from plateaukit.utils import dict_key_to_camel_case


@lru_cache(maxsize=32)
def _north_first(epsg):
    """Internal coordinates follow CRS axes. GeoJSON always uses x, y."""
    return CRS.from_epsg(epsg).axis_info[0].direction in ("north", "south")


class FeatureGenerator:
    def __init__(
        self,
        altitude: bool = False,
        include_object_type: bool = True,
        allow_geometry_collection: bool = True,
    ):
        self.altitude = altitude
        self.include_object_type = include_object_type
        self.allow_geometry_collection = allow_geometry_collection

    def _to_feature(self, feature_geometry, *, properties: dict[str, Any]):
        _properties = {}

        _properties |= dict_key_to_camel_case(properties)

        feat = Feature(
            geometry=feature_geometry,
            properties=_properties,
        )

        return feat

    def yield_feature(
        self,
        document: IRDocument,
    ):

        swap = _north_first(document.metadata.epsg if document.metadata else 4326)

        def position(point):
            x, y, z = point
            if swap:
                x, y = y, x
            return [x, y, z] if self.altitude else [x, y]

        for obj in document.city_objects:
            geometries = [g for g in obj.geometry if g.boundaries]
            if not geometries:
                continue
            lod = min(g.lod for g in geometries)
            polygons = []
            for geom in geometries:
                if geom.lod != lod:
                    continue
                if geom.type == "MultiPoint":
                    polygons.append(MultiPoint([position(p) for p in geom.boundaries]))
                elif geom.type == "MultiLineString":
                    polygons.append(
                        MultiLineString(
                            [[position(p) for p in line] for line in geom.boundaries]
                        )
                    )
                else:
                    surfaces = (
                        geom.boundaries[0] if geom.type == "Solid" else geom.boundaries
                    )
                    polygons.extend(
                        Polygon([[position(p) for p in ring] for ring in surface])
                        for surface in surfaces
                    )

            properties = dict(obj.attributes) if obj.attributes else {}

            properties["_gml_id"] = obj.id

            if self.include_object_type:
                properties["type"] = obj.type

            if len(polygons) == 1:
                feature = self._to_feature(polygons[0], properties=properties)
                yield feature
            else:
                if self.allow_geometry_collection:
                    feature = self._to_feature(
                        GeometryCollection(polygons), properties=properties
                    )
                    yield feature
                else:
                    for polygon in polygons:
                        feature = self._to_feature(polygon, properties=properties)
                        yield feature


class GeoJSONWriter:
    def transform(
        self,
        document: IRDocument,
        *,
        altitude: bool = False,
        include_object_type: bool = False,
        seq: bool = False,
    ) -> list | dict:
        feature_generator = FeatureGenerator(
            altitude=altitude, include_object_type=include_object_type
        )

        if seq:
            lines = [feature for feature in feature_generator.yield_feature(document)]

            return lines

        else:
            features = [
                feature for feature in feature_generator.yield_feature(document)
            ]

            return FeatureCollection(features)

    def write_to(
        self,
        document_or_readable,
        outfile: str,
        *,
        altitude: bool = False,
        include_object_type: bool = True,
        seq=False,
    ):
        from plateaukit.exporters._json import write_json

        write_json(
            document_or_readable,
            outfile,
            self.transform,
            seq,
            altitude=altitude,
            include_object_type=include_object_type,
        )
