"""Thematic surfaces, nested objects, DM geometry and streamed TINs."""

from io import BytesIO

import pytest
from lxml import etree

from plateaukit.readers.citygml.constants import default_nsmap
from plateaukit.readers.citygml.parsers import PLATEAUCityObjectParser

NS = {
    **default_nsmap,
    "uro": "https://www.geospatial.jp/iur/uro/3.2",
    "urf": "https://www.geospatial.jp/iur/urf/3.2",
}
DECL = " ".join(f'xmlns:{k}="{v}"' for k, v in NS.items())
RING = """<gml:exterior><gml:LinearRing><gml:posList>
1 2 3 4 5 6 7 8 9 1 2 3</gml:posList></gml:LinearRing></gml:exterior>"""
POLYGON = f"<gml:surfaceMember><gml:Polygon>{RING}</gml:Polygon></gml:surfaceMember>"


def parse(tag, body):
    element = etree.fromstring(f'<{tag} {DECL} gml:id="root">{body}</{tag}>')
    return PLATEAUCityObjectParser(nsmap=NS).parse(element)


@pytest.mark.parametrize("lod", ["2", "3"])
def test_nested_building_parts_and_semantic_surfaces(lod):
    walls = "".join(
        f"""<bldg:boundedBy><bldg:{role}>
        <bldg:lod{lod}MultiSurface>{POLYGON}</bldg:lod{lod}MultiSurface>
        </bldg:{role}></bldg:boundedBy>"""
        for role in ("WallSurface", "RoofSurface", "GroundSurface", "WallSurface")
    )
    obj = parse(
        "bldg:Building",
        f"""<bldg:consistsOfBuildingPart>
      <bldg:BuildingPart gml:id="part"><bldg:measuredHeight>12</bldg:measuredHeight>
      {walls}</bldg:BuildingPart></bldg:consistsOfBuildingPart>""",
    )
    (part,) = obj.attributes["building_parts"]
    assert part["id"] == "part" and part["measured_height"] == 12
    (geom,) = obj.geometry
    assert geom.lod == lod
    assert len(geom.boundaries) == 4
    assert geom.semantics == {
        "surfaces": [
            {"type": "WallSurface"},
            {"type": "RoofSurface"},
            {"type": "GroundSurface"},
        ],
        "values": [0, 1, 2, 0],
    }


def test_road_uses_referenced_traffic_geometry_once():
    obj = parse(
        "tran:Road",
        f"""<tran:lod2MultiSurface><gml:surfaceMember xlink:href="#p"/></tran:lod2MultiSurface>
      <tran:trafficArea><tran:TrafficArea gml:id="p">
      <tran:function>lane</tran:function><tran:lod2MultiSurface>{POLYGON}</tran:lod2MultiSurface>
      </tran:TrafficArea></tran:trafficArea>
      <tran:auxiliaryTrafficArea><tran:AuxiliaryTrafficArea gml:id="q">
      <tran:lod2MultiSurface>{POLYGON}</tran:lod2MultiSurface></tran:AuxiliaryTrafficArea>
      </tran:auxiliaryTrafficArea>""",
    )
    (geom,) = obj.geometry
    assert geom.lod == "2" and geom.semantics["values"] == [0, 1]
    assert obj.attributes["traffic_areas"][0]["function"] == "lane"


def test_planning_attributes():
    obj = parse(
        "urf:UseDistrict",
        f"""<urf:notificationNumber>ABC</urf:notificationNumber>
       <urf:area>130.4</urf:area><urf:validFrom>2023-01-01</urf:validFrom>
       <urf:lod1MultiSurface>{POLYGON}</urf:lod1MultiSurface>""",
    )
    assert obj.attributes["object_type"] == "UseDistrict"
    assert obj.attributes["valid_from"] == "2023-01-01"
    assert obj.attributes["area"] == 130.4
    assert obj.attributes["notification_number"] == "ABC"


def test_all_risk_scenarios_are_preserved():
    kinds = [
        "RiverFlooding",
        "RiverFlooding",
        "ReservoirFlooding",
        "HighTide",
        "InlandFlooding",
        "Tsunami",
        "LandSlide",
    ]
    body = "".join(
        f"""<uro:bldgDisasterRiskAttribute><uro:{kind}RiskAttribute>
      <uro:description>zone</uro:description><uro:rank>{index}</uro:rank>
      <uro:depth>-9999</uro:depth></uro:{kind}RiskAttribute></uro:bldgDisasterRiskAttribute>"""
        for index, kind in enumerate(kinds)
    )
    obj = parse("bldg:Building", body)
    risks = obj.attributes["disaster_risks"]
    assert [r["type"] for r in risks] == [kind + "RiskAttribute" for kind in kinds]
    assert [r["rank"] for r in risks] == list("0123456")
    assert all(r["depth"] is None for r in risks)


def test_dm_furniture_and_vegetation():
    obj = parse(
        "frn:CityFurniture",
        f"""<frn:class>post</frn:class>
       <uro:frnDmAttribute><uro:DmGeometricAttribute><uro:lod0Geometry>
       <gml:MultiCurve><gml:curveMember><gml:LineString><gml:posList>1 2 3 4 5 6</gml:posList>
       </gml:LineString></gml:curveMember></gml:MultiCurve></uro:lod0Geometry>
       </uro:DmGeometricAttribute></uro:frnDmAttribute>
       <frn:lod3Geometry><gml:MultiSurface>{POLYGON}</gml:MultiSurface></frn:lod3Geometry>""",
    )
    assert obj.attributes["class"] == "post"
    assert {(g.type, g.lod) for g in obj.geometry} == {
        ("MultiLineString", "0"),
        ("MultiSurface", "3"),
    }
    tree = parse(
        "veg:SolitaryVegetationObject",
        """<veg:height>3.5</veg:height>
       <uro:vegDmAttribute><uro:DmGeometricAttribute><uro:lod0Geometry><gml:Point><gml:pos>1 2 3</gml:pos></gml:Point>
       </uro:lod0Geometry></uro:DmGeometricAttribute></uro:vegDmAttribute>""",
    )
    assert tree.attributes["height"] == 3.5
    assert tree.geometry[0].boundaries == [(1.0, 2.0, 3.0)]
    cover = parse(
        "veg:PlantCover",
        f"""<veg:lod2MultiSolid><gml:MultiSolid><gml:solidMember>
       <gml:Solid>{POLYGON}</gml:Solid></gml:solidMember></gml:MultiSolid></veg:lod2MultiSolid>""",
    )
    assert cover.geometry[0].type == "Solid"


def test_tin_stream_discards_processed_nodes():
    triangle = f"<gml:Triangle>{RING}</gml:Triangle>"
    data = f"""<dem:ReliefFeature {DECL} gml:id="terrain">
      <dem:reliefComponent><dem:TINRelief><dem:tin><gml:TriangulatedSurface>
      <gml:trianglePatches>{triangle * 500}</gml:trianglePatches>
      </gml:TriangulatedSurface></dem:tin></dem:TINRelief></dem:reliefComponent>
      </dem:ReliefFeature>""".encode()
    parser = PLATEAUCityObjectParser(nsmap=NS)
    events = etree.iterparse(BytesIO(data), tag="{*}Triangle")
    for _, elem in events:
        parser.geometry_parser.consume_triangle(elem)
        assert elem.getprevious() is None and not len(elem)
    streamed = parser.parse(events.root)
    assert streamed == parser.parse(etree.fromstring(data))
    assert len(streamed.geometry[0].boundaries) == 500
