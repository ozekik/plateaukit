import pytest

from plateaukit.exporters.cityjson.writer import CityJSONWriter
from plateaukit.exporters.geojson.writer import GeoJSONWriter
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


@pytest.mark.parametrize("writer", [GeoJSONWriter(), CityJSONWriter()])
def test_sequence_streaming(tmp_path, writer):
    from pathlib import Path

    from plateaukit.readers.citygml.reader import CityGMLReader
    from plateaukit.readers.citygml.source import DatasetSource
    from plateaukit.transformers.filter_lod import LODFilteringTransformer
    from plateaukit.transformers.reprojection import ReprojectionTransformer

    archive = next(Path(__file__).with_name("fixtures").glob("*5_op.zip"))
    source = DatasetSource.from_path(archive, ["bldg"], "sample")
    stream = CityGMLReader().scan_files(source.files, zipfile=archive)
    ReprojectionTransformer(target_epsg=3857).transform(stream)
    if isinstance(writer, CityJSONWriter):
        LODFilteringTransformer(mode="highest").transform(stream)
    expected = tmp_path / "expected"
    actual = tmp_path / "actual"
    writer.write_to(stream.read(), expected, seq=True)
    writer.write_to(stream, actual, seq=True)
    assert expected.read_bytes() == actual.read_bytes()
    assert len(actual.read_bytes().splitlines()) >= 2909


def test_worker_errors_are_visible(tmp_path):
    from plateaukit.parallel import run_batches

    with pytest.raises(ValueError):
        run_batches(int, [("1", 10), ("invalid", 10)], "test")
