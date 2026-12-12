"""Small, original fixtures for i-UR versions used by PLATEAU."""

from io import BytesIO

import pytest

from plateaukit.readers.citygml.parsers import PLATEAUCityGMLParser

URO = "https://www.geospatial.jp/iur/uro/3.2"
URF = "https://www.geospatial.jp/iur/urf/3.2"
RING = """<gml:LinearRing><gml:posList>
    36 137 10   36 138 10
    37 137 10 36 137 10
</gml:posList></gml:LinearRing>"""
SURFACE = f"""<gml:MultiSurface><gml:surfaceMember><gml:Polygon>
<gml:exterior>{RING}</gml:exterior>
<gml:interior>{RING.replace("138", "137.5")}</gml:interior>
</gml:Polygon></gml:surfaceMember></gml:MultiSurface>"""
CODES = b"""<gml:Dictionary xmlns:gml="http://www.opengis.net/gml">
<gml:dictionaryEntry><gml:Definition>
<gml:description>Test River</gml:description><gml:name>101</gml:name>
</gml:Definition></gml:dictionaryEntry>
</gml:Dictionary>"""


def parse(obj, *, uro=URO):
    stream = BytesIO(
        f"""<CityModel xmlns="http://www.opengis.net/citygml/2.0"
        xmlns:gml="http://www.opengis.net/gml"
        xmlns:bldg="http://www.opengis.net/citygml/building/2.0"
        xmlns:wtr="http://www.opengis.net/citygml/waterbody/2.0"
        xmlns:luse="http://www.opengis.net/citygml/landuse/2.0"
        xmlns:planning="{URF}" xmlns:u="{uro}">
        <gml:boundedBy><gml:Envelope srsName="http://www.opengis.net/def/crs/EPSG/0/6697"/></gml:boundedBy>
        <cityObjectMember>{obj}</cityObjectMember>
        </CityModel>""".encode()
    )
    parser = PLATEAUCityGMLParser(
        target_epsg=6697,
        codelist_file_map={"../../codelists/river.xml": BytesIO(CODES)},
    )
    (obj,) = parser.parse(stream).city_objects
    return obj


@pytest.mark.parametrize(
    "tag,expected",
    [
        ("luse:LandUse", "LandUse"),
        ("wtr:WaterBody", "WaterBody"),
        ("planning:UrbanPlanningArea", "GenericCityObject"),
    ],
)
def test_v5_multisurface(tag, expected):
    ns = tag.split(":")[0]
    obj = parse(f"""<{tag} gml:id="x">
      <gml:name>Example</gml:name>
      <{ns}:lod1MultiSurface>{SURFACE}</{ns}:lod1MultiSurface>
    </{tag}>""")
    assert obj.type == expected
    assert obj.attributes["name"] == "Example"
    if ns == "planning":
        assert obj.attributes["object_type"] == "UrbanPlanningArea"
    (geom,) = obj.geometry
    assert geom.type == "MultiSurface"
    assert geom.lod == "1"
    exterior, interior = geom.boundaries[0]
    assert exterior[1] == (36, 138, 10)
    assert interior[1] == (36, 137.5, 10)


@pytest.mark.parametrize(
    "uro,prop,kind",
    [
        (
            "https://www.geospatial.jp/iur/uro/2.0",
            "buildingDisasterRiskAttribute",
            "BuildingRiverFloodingRiskAttribute",
        ),
        (
            "https://www.geospatial.jp/iur/uro/3.1",
            "bldgDisasterRiskAttribute",
            "RiverFloodingRiskAttribute",
        ),
        (URO, "bldgDisasterRiskAttribute", "RiverFloodingRiskAttribute"),
    ],
)
def test_river_risk(uro, prop, kind):
    obj = parse(
        f"""<bldg:Building gml:id="b">
      <u:{prop}><u:{kind}>
      <u:description codeSpace="../../codelists/river.xml">101</u:description>
      <u:depth>0.9</u:depth><u:duration>-9999</u:duration>
      </u:{kind}></u:{prop}>
      </bldg:Building>""",
        uro=uro,
    )
    risk = obj.attributes["river_flooding_risk"]["Test River"]
    assert risk["depth"] == 0.9
    assert risk["duration"] is None


def test_waterbody_nested_codelist():
    obj = parse("""<wtr:WaterBody gml:id="f">
        <u:floodingRiskAttribute><u:RiverFloodingRiskAttribute>
        <u:description codeSpace="../../../../codelists/river.xml">101</u:description>
        <u:rank>2</u:rank>
        </u:RiverFloodingRiskAttribute></u:floodingRiskAttribute>
        </wtr:WaterBody>""")
    assert obj.attributes["river_flooding_risk"]["Test River"]["rank"] == "2"


def test_v5_point_cloud_metadata_and_inline_points():
    obj = parse("""<bldg:Building gml:id="b">
        <bldg:yearOfConstruction>0001</bldg:yearOfConstruction>
        <u:pointCloud><u:PointCloud gml:id="pcl_1">
            <u:pointFile>../points/sample.laz</u:pointFile>
            <u:pointFileSrsName>EPSG:6697</u:pointFileSrsName>
            <u:mimeType>application/vnd.laszip</u:mimeType>
        </u:PointCloud></u:pointCloud>
        <u:pointCloud><u:PointCloud gml:id="pcl_2">
            <u:points><gml:MultiPoint><gml:pointMember><gml:Point>
            <gml:pos>36 137 10</gml:pos>
            </gml:Point></gml:pointMember></gml:MultiPoint></u:points>
        </u:PointCloud></u:pointCloud>
        </bldg:Building>""")
    assert "year_of_construction" not in obj.attributes
    external, inline = obj.attributes["point_clouds"]
    assert external["pointFile"] == "../points/sample.laz"
    assert external["pointFileSrsName"] == "EPSG:6697"
    assert inline["id"] == "pcl_2"
    assert inline["points"] == [(36.0, 137.0, 10.0)]


def test_codelists_parse_only_once_across_members_and_files(monkeypatch):
    from plateaukit.readers.citygml.parsers import CodelistParser

    calls = []
    original = CodelistParser.parse

    def track(self, file):
        calls.append(file)
        return original(self, file)

    monkeypatch.setattr(CodelistParser, "parse", track)
    used = BytesIO(CODES)
    parser = PLATEAUCityGMLParser(
        codelist_file_map={
            "../../codelists/river.xml": used,
            "../../codelists/unused.xml": BytesIO(b"unused"),
        }
    )
    for prefix in ("../../", "../../../../"):
        stream = BytesIO(
            f"""<CityModel xmlns="http://www.opengis.net/citygml/2.0"
            xmlns:gml="http://www.opengis.net/gml"
            xmlns:luse="http://www.opengis.net/citygml/landuse/2.0">
            <gml:boundedBy><gml:Envelope srsName="http://www.opengis.net/def/crs/EPSG/0/6697"/></gml:boundedBy>
            <cityObjectMember><luse:LandUse gml:id="x">
            <gml:name codeSpace="{prefix}codelists/river.xml">101</gml:name>
            </luse:LandUse></cityObjectMember></CityModel>""".encode()
        )
        (obj,) = parser.parse(stream).city_objects
        assert obj.attributes["name"] == "Test River"
    assert calls == [used]
