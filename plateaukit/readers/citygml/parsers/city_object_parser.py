import pyproj
from lxml import etree

from plateaukit.readers.citygml.constants import default_nsmap
from plateaukit.readers.citygml.extractors import city_object_extractors as extractors
from plateaukit.readers.citygml.ir_models import Building, IRCityObject
from plateaukit.readers.citygml.parsers.codelist_parser import Codelists
from plateaukit.readers.citygml.parsers.geometry_parser import GeometryParser
from plateaukit.readers.citygml.parsers.namespaces import WATER, namespaces
from plateaukit.readers.citygml.parsers.xml_models.city_object import CityObjectXML

# CityGML element name -> CityJSON object type and intermediate model.
OBJECT_TYPES = {
    f"{{{default_nsmap['bldg']}}}BuildingPart": ("BuildingPart", Building),
    f"{{{default_nsmap['frn']}}}CityFurniture": ("CityFurniture", IRCityObject),
    f"{{{default_nsmap['veg']}}}SolitaryVegetationObject": (
        "SolitaryVegetationObject",
        IRCityObject,
    ),
    f"{{{default_nsmap['veg']}}}PlantCover": ("PlantCover", IRCityObject),
    f"{{{default_nsmap['tran']}}}TrafficArea": ("GenericCityObject", IRCityObject),
    f"{{{default_nsmap['tran']}}}AuxiliaryTrafficArea": (
        "GenericCityObject",
        IRCityObject,
    ),
    f"{{{default_nsmap['bldg']}}}Building": ("Building", Building),
    f"{{{default_nsmap['tran']}}}Road": ("Road", IRCityObject),
    f"{{{default_nsmap['brid']}}}Bridge": ("Bridge", IRCityObject),
    f"{{{default_nsmap['luse']}}}LandUse": ("LandUse", IRCityObject),
    f"{{{WATER}}}WaterBody": ("WaterBody", IRCityObject),
    f"{{{default_nsmap['tran']}}}Railway": ("Railway", IRCityObject),
    f"{{{default_nsmap['tran']}}}Track": ("GenericCityObject", IRCityObject),
    f"{{{default_nsmap['tran']}}}Square": ("TransportSquare", IRCityObject),
    f"{{{default_nsmap['dem']}}}ReliefFeature": ("TINRelief", IRCityObject),
}


class CityObjectParser:
    """Parsing context shared by all members of a CityGML document."""

    def __init__(
        self,
        *,
        transformer: pyproj.Transformer | None = None,
        nsmap: dict[str, str],
        codelist_map: Codelists | dict | None = None,
    ):
        self.transformer = transformer
        self.nsmap = namespaces(nsmap)
        self.codelist_map = (
            codelist_map
            if isinstance(codelist_map, Codelists)
            else Codelists(codelist_map)
        )
        self.geometry_parser = GeometryParser(transformer=transformer)


class PLATEAUCityObjectParser(CityObjectParser):
    """Dispatch XML elements to the corresponding models and extractors."""

    def parse(self, element: etree._Element) -> IRCityObject:
        definition = OBJECT_TYPES.get(element.tag)
        if etree.QName(element).namespace == self.nsmap["urf"]:
            definition = ("GenericCityObject", IRCityObject)
        if definition is None:
            raise NotImplementedError(f"Unknown object type: {element.tag}")

        kind, model = definition
        xml = CityObjectXML(element, nsmap=self.nsmap, codelist_map=self.codelist_map)
        object_id = xml.get_gml_id()
        if kind in {"Building", "BuildingPart"}:
            attributes = extractors.building_attributes(xml)
            parts = extractors.child_attributes(xml, ("bldg:consistsOfBuildingPart",))
            if parts:
                attributes["building_parts"] = parts
        elif kind == "Bridge":
            attributes = {"_gml_id": object_id}
        elif kind == "TINRelief":
            attributes = {}
        else:
            attributes = extractors.feature_attributes(xml)
            if kind == "GenericCityObject":
                attributes["object_type"] = etree.QName(element).localname
            if etree.QName(element).namespace == self.nsmap["tran"]:
                areas = extractors.child_attributes(
                    xml, ("tran:trafficArea", "tran:auxiliaryTrafficArea")
                )
                if areas:
                    attributes["traffic_areas"] = areas

        risks = extractors.disaster_risks(xml)
        if risks:
            attributes["disaster_risks"] = risks
        clouds = extractors.point_clouds(xml)
        if clouds:
            attributes["point_clouds"] = clouds

        return model(
            type=kind,
            id=object_id,
            attributes=attributes,
            geometry=self.geometry_parser.parse(element),
        )
