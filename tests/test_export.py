import pytest

from plateaukit.exporters.geojson.writer import GeoJSONWriter
from plateaukit.exporters.cityjson.writer import CityJSONWriter
from plateaukit.readers.citygml.ir_models import (
    IRCityObject,
    IRDocument,
    IRGeometry,
    IRMetadata,
)


@pytest.mark.parametrize("kind", ["Solid", "MultiSurface"])
def test_holes_and_lod3(kind):
    exterior = [(35, 139, 0), (36, 139, 0), (35, 140, 0), (35, 139, 0)]
    interior = [(35.1, 139.1, 0), (35.2, 139.1, 0), (35.1, 139.2, 0), (35.1, 139.1, 0)]
    surfaces = [[exterior, interior]]
    geometry = IRGeometry(kind, "3", [surfaces] if kind == "Solid" else surfaces)
    doc = IRDocument(IRMetadata(4326), [IRCityObject("Building", "b", [geometry])])
    (feature,) = GeoJSONWriter().transform(doc, seq=True, altitude=True)
    outer, hole = feature["geometry"]["coordinates"]
    assert outer[0] == [139, 35, 0] and hole[0] == [139.1, 35.1, 0]
    city = CityJSONWriter().transform(doc)
    assert len(city["vertices"]) == 6
    assert city["CityObjects"]["b"]["geometry"][0]["lod"] == "3"
