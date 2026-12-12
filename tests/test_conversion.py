import json

import pytest
from pyproj import Transformer

from plateaukit import Dataset
from plateaukit.readers.citygml.ir_models import (
    IRCityObject,
    IRDocument,
    IRGeometry,
    IRMetadata,
)
from plateaukit.transformers.shift_to_ground import ShiftToGroundTransformer
from tests.test_parser import document


def building(key="a"):
    return f"""<bldg:Building gml:id="{key}">
    <bldg:lod0FootPrint><gml:MultiSurface><gml:surfaceMember><gml:Polygon>
    <gml:exterior><gml:LinearRing><gml:posList>35 139 8 35 140 9 36 139 10 35 139 8</gml:posList></gml:LinearRing></gml:exterior>
    </gml:Polygon></gml:surfaceMember></gml:MultiSurface></bldg:lod0FootPrint></bldg:Building>"""


@pytest.fixture
def sample(tmp_path, monkeypatch):
    from types import SimpleNamespace

    folder = tmp_path / "udx" / "bldg"
    folder.mkdir(parents=True)
    (folder / "one.gml").write_bytes(document(building(), building("b")).getvalue())
    monkeypatch.setattr(
        "plateaukit.core.export.Config",
        lambda: SimpleNamespace(datasets={"sample": {"citygml": str(tmp_path)}}),
    )
    return Dataset("sample"), tmp_path / "out.json"


@pytest.mark.parametrize("fmt", ["geojson", "cityjson"])
@pytest.mark.parametrize(
    "selection,classes,expected",
    [
        ([], None, []),
        (None, [], []),
        (["b"], ["Building"], ["b"]),
        (None, ["Road"], []),
        (None, None, ["a", "b"]),
    ],
)
def test_filters(sample, fmt, selection, classes, expected):
    ds, path = sample
    getattr(ds, "to_" + fmt)(path, selection=selection, object_types=classes)
    data = json.loads(path.read_bytes())
    ids = (
        list(data["CityObjects"])
        if fmt == "cityjson"
        else [f["properties"]["gmlId"] for f in data["features"]]
    )
    assert ids == expected


@pytest.mark.parametrize("epsg", [4326, 3857, 6677, 6697])
def test_xy(sample, epsg):
    ds, path = sample
    ds.to_geojson(path, target_epsg=epsg)
    point = json.loads(path.read_bytes())["features"][0]["geometry"]["coordinates"][0][
        0
    ]
    assert point == pytest.approx(
        Transformer.from_crs(6697, epsg, always_xy=True).transform(139, 35, 8), abs=1e-5
    )


def test_ground(sample):
    ds, path = sample
    ds.to_cityjson(path, ground=True)
    assert min(p[2] for p in json.loads(path.read_bytes())["vertices"]) == 0
    surfaces = [IRGeometry("MultiSurface", "0", [[[(0, 0, z)]]]) for z in [10, -2]]
    doc = IRDocument(IRMetadata(4326), [IRCityObject("Building", "a", surfaces)])
    ShiftToGroundTransformer().transform_document(doc)
    assert [g.boundaries[0][0][0][2] for g in surfaces] == [12, 0]


@pytest.mark.parametrize("seq", [False, True])
@pytest.mark.parametrize("split", [1, 2])
def test_strict_preserves_previous_output(sample, seq, split):
    ds, path = sample
    folder = path.parent / "udx" / "bldg"
    (folder / "two.gml").write_bytes(
        document('<bldg:Invalid gml:id="bad"/>').getvalue()
    )
    targets = (
        [path] if split == 1 else [path.with_stem("out.1"), path.with_stem("out.2")]
    )
    for target in targets:
        target.write_text("previous")
    with pytest.raises(ValueError, match=r"two.gml.*bad.*Unknown object type"):
        ds.to_geojson(path, strict=True, seq=seq, split=split)
    assert all(target.read_text() == "previous" for target in targets)


def test_conversion_summary(sample, monkeypatch):
    from plateaukit.exporters import parallel_writer

    ds, path = sample
    (path.parent / "udx" / "bldg" / "bad.gml").write_bytes(
        document('<bldg:Invalid gml:id="bad"/>').getvalue()
    )
    reports = []
    monkeypatch.setattr(
        parallel_writer.logger, "info", lambda msg, *args: reports.append(args)
    )
    with pytest.warns(UserWarning, match=r"bad.gml.*bad"):
        ds.to_geojson(path, selection=["b", "bad"])
    assert reports == [(3, 1, 1, 1)]
    assert len(json.loads(path.read_bytes())["features"]) == 1


def test_large_reprojection_keeps_topology():
    from plateaukit.transformers.reprojection import ReprojectionTransformer

    ring = [(35, 139 + i / 100000, 9) for i in range(9000)]
    geom = IRGeometry("Solid", "2", [[[ring, ring[:4]]]])
    doc = IRDocument(IRMetadata(4326), [IRCityObject("Building", "x", [geom])])
    ReprojectionTransformer(target_epsg=3857).transform_document(doc)
    outer, inner = geom.boundaries[0][0]
    assert len(outer) == 9000 and inner == outer[:4]
    assert outer[8192] == pytest.approx(
        Transformer.from_crs(4326, 3857).transform(*ring[8192])
    )


def test_cli_strict_and_ground(sample):
    from click.testing import CliRunner

    from plateaukit.cli.cli import cli

    _, path = sample
    folder = path.parent / "udx" / "bldg"
    runner = CliRunner()
    source = folder / "one.gml"
    for fmt in ("geojson", "cityjson"):
        result = runner.invoke(
            cli, ["export-" + fmt, "--ground", "--strict", str(source), str(path)]
        )
        assert result.exit_code == 0, result.exception
        data = json.loads(path.read_bytes())
        if fmt == "cityjson":
            assert min(v[2] for v in data["vertices"]) == 0
    source.write_bytes(document('<bldg:Invalid gml:id="fail"/>').getvalue())
    result = runner.invoke(cli, ["export-cityjson", "--strict", str(source), str(path)])
    assert result.exit_code != 0 and "fail" in str(result.exception)
