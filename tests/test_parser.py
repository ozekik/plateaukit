from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from lxml import etree

from plateaukit.readers.citygml.constants import default_nsmap
from plateaukit.readers.citygml.parsers import (
    PLATEAUCityGMLParser,
    PLATEAUCityObjectParser,
)

NS = {**default_nsmap, "uro": "https://www.geospatial.jp/iur/uro/3.0"}
DECL = " ".join(f'xmlns:{key}="{uri}"' for key, uri in NS.items())
RING = """<gml:exterior><gml:LinearRing>
<gml:posList>1 2 3 4 5 6 7 8 9 1 2 3</gml:posList>
</gml:LinearRing></gml:exterior>"""
SURFACE = f"<gml:surfaceMember><gml:Polygon>{RING}</gml:Polygon></gml:surfaceMember>"


def document(*objects):
    members = "".join(
        f"<core:cityObjectMember>{obj}</core:cityObjectMember>" for obj in objects
    )
    return BytesIO(
        f"""<core:CityModel {DECL}>
    <gml:boundedBy><gml:Envelope srsName="http://www.opengis.net/def/crs/EPSG/0/6697"/></gml:boundedBy>
    {members}</core:CityModel>""".encode()
    )


@pytest.mark.parametrize("version", [2, 4, 5])
def test_taiji(version):
    path = next(
        Path(__file__).with_name("fixtures").glob(f"30422_*citygml_{version}_op.zip")
    )
    with ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.endswith("50352795_bldg_6697_op.gml"))
        with z.open(name) as stream:
            obj = next(PLATEAUCityGMLParser().iterparse(stream))
    assert obj.type == "Building"
    assert obj.id == "bldg_af2c446b-526c-4b94-84c3-04312f0de547"
    assert obj.attributes["building_id"] == "30422-bldg-130"
    assert obj.attributes["measured_height"] == 4.0
    assert [(g.type, g.lod) for g in obj.geometry] == [
        ("MultiSurface", "0"),
        ("Solid", "1"),
    ]
    assert obj.geometry[0].semantics["values"] == [0]
    assert len(obj.geometry[1].boundaries[0]) >= 4


@pytest.mark.parametrize(
    "tag,prop,lod",
    [
        ("tran:Road", "tran:lod1MultiSurface", "1"),
        ("brid:Bridge", "brid:lod2MultiSurface", "2"),
        ("bldg:Building", "bldg:lod0FootPrint", "0"),
    ],
)
def test_surface(tag, prop, lod):
    root = etree.fromstring(
        f'<{tag} {DECL} gml:id="id"><{prop}>{SURFACE}</{prop}></{tag}>'
    )
    obj = PLATEAUCityObjectParser(nsmap=NS).parse(root)
    assert obj.type == tag.split(":")[1]
    (geom,) = obj.geometry
    assert geom.lod == lod
    assert geom.boundaries == [[[(1, 2, 3), (4, 5, 6), (7, 8, 9), (1, 2, 3)]]]
    assert geom.semantics == {
        "surfaces": [{"type": "+" + prop.split(":")[1]}],
        "values": [0],
    }


def test_bounded_bridge():
    root = etree.fromstring(f"""<brid:Bridge {DECL} gml:id="bridge">
      <brid:boundedBy><brid:WallSurface><brid:lod2MultiSurface>{SURFACE}</brid:lod2MultiSurface>
      </brid:WallSurface></brid:boundedBy></brid:Bridge>""")
    obj = PLATEAUCityObjectParser(nsmap=NS).parse(root)
    assert obj.attributes == {"_gml_id": "bridge"}
    assert obj.geometry[0].lod == "2"


def test_building_attributes():
    root = etree.fromstring(f"""<bldg:Building {DECL} gml:id="id">
      <gen:stringAttribute name="建物ID"><gen:value>abc</gen:value></gen:stringAttribute>
      <bldg:usage codeSpace="usage.xml">1</bldg:usage>
      <bldg:measuredHeight>-9999</bldg:measuredHeight>
      <bldg:storeysAboveGround>9999</bldg:storeysAboveGround>
      <bldg:storeysBelowGround>0</bldg:storeysBelowGround>
      </bldg:Building>""")
    parser = PLATEAUCityObjectParser(
        nsmap=NS, codelist_map={"usage.xml": {"1": "住宅"}}
    )
    assert parser.parse(root).attributes == {
        "building_id": "abc",
        "usage": "住宅",
        "storeys_below_ground": 0,
    }


def test_stream_filter_and_rewind():
    stream = document('<tran:Road gml:id="a"/>', '<tran:Road gml:id="b"/>')
    parser = PLATEAUCityGMLParser()
    assert [o.id for o in parser.iterparse(stream, selection=["b"])] == ["b"]
    assert stream.tell() == 0


def test_tin_relief():
    root = etree.fromstring(f"""<dem:ReliefFeature {DECL} gml:id="dem">
      <dem:reliefComponent><dem:TINRelief><dem:tin><gml:Triangle>{RING}</gml:Triangle>
      </dem:tin></dem:TINRelief></dem:reliefComponent></dem:ReliefFeature>""")
    obj = PLATEAUCityObjectParser(nsmap=NS).parse(root)
    assert obj.type == "TINRelief"
    (geom,) = obj.geometry
    assert geom.type == "CompositeSurface"
    assert geom.boundaries == [[[(1, 2, 3), (4, 5, 6), (7, 8, 9), (1, 2, 3)]]]


def test_eager_parse_includes_first_member_and_skips_unknown_members():
    stream = document(
        '<tran:Road gml:id="a"/>', "<core:Unknown/>", '<tran:Road gml:id="b"/>'
    )
    with pytest.warns(UserWarning, match="Unknown object type"):
        result = PLATEAUCityGMLParser().parse(stream)
    assert [o.id for o in result.city_objects] == ["a", "b"]
    assert PLATEAUCityGMLParser().parse(document()).city_objects == []
