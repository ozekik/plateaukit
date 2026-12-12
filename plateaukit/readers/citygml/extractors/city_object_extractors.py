from lxml import etree

from plateaukit.readers.citygml.parsers.xml_models.city_object import CityObjectXML


def _parse_float(value: str) -> float | None:
    # SPEC: 値が不明な場合は-9999とする
    # https://www.mlit.go.jp/plateaudocument/toc4/toc4_01/toc4_01_05/toc4_01_05_07/
    if float(value) == -9999:
        return None
    else:
        return float(value)


def _parse_int(value: str) -> int | None:
    # SPEC: 値が不明な場合は-9999とする。非負整数型の値が不明な場合は9999とする
    # https://www.mlit.go.jp/plateaudocument/toc4/toc4_01/toc4_01_05/toc4_01_05_06/
    if value == "-9999" or value == "9999":
        return None
    else:
        return int(value)


def _get_string_attribute(xml: CityObjectXML, name) -> str | None:
    # NOTE: XML namespace may lack the "gen" prefix
    path = f"./gen:stringAttribute[@name='{name}']/gen:value"
    result = xml.find(path, xml.nsmap)
    return result.text if result is not None else None


def get_name(xml: CityObjectXML) -> str | None:
    value = xml._get_codespace_attribute("./gml:name")
    return value


def get_usage(xml: CityObjectXML) -> str | None:
    value = xml._get_codespace_attribute("./bldg:usage")
    return value


def get_district_plan(xml: CityObjectXML) -> str | None:
    try:
        value = _get_string_attribute(xml, name="地区計画")
    except etree.XPathError:
        value = None
    return value


def get_building_id(xml: CityObjectXML) -> str | None:
    path = "./uro:buildingIDAttribute/uro:BuildingIDAttribute/uro:buildingID"
    return xml._get_codespace_attribute(path) or _get_string_attribute(
        xml, name="建物ID"
    )


def get_measured_height(xml: CityObjectXML) -> float | None:
    result = xml.find("./bldg:measuredHeight", xml.nsmap)
    value = result.text if result is not None else None
    value = _parse_float(value) if value is not None else None
    return value


def get_year_of_construction(xml: CityObjectXML) -> int | None:
    value = xml._get_codespace_attribute("./bldg:yearOfConstruction")
    # PLATEAU standard procedure, table 5-13: unknown xs:gYear.
    return _parse_int(value) if value and value != "0001" else None


def get_storeys_above_ground(xml: CityObjectXML) -> int | None:
    result = xml.find("./bldg:storeysAboveGround", xml.nsmap)
    value = result.text if result is not None else None
    value = _parse_int(value) if value is not None else None
    return value


def get_storeys_below_ground(xml: CityObjectXML) -> int | None:
    result = xml.find("./bldg:storeysBelowGround", xml.nsmap)
    value = result.text if result is not None else None
    value = _parse_int(value) if value is not None else None
    return value


RIVER_PATHS = (
    "uro:bldgDisasterRiskAttribute/uro:RiverFloodingRiskAttribute",
    "uro:buildingDisasterRiskAttribute/uro:BuildingRiverFloodingRiskAttribute",
    "uro:floodingRiskAttribute/uro:RiverFloodingRiskAttribute",
    "uro:floodingRiskAttribute/uro:WaterBodyRiverFloodingRiskAttribute",
)


def _river_attributes(xml: CityObjectXML):
    for path in RIVER_PATHS:
        yield from xml.iterfind(path, xml.nsmap)


def _measure(xml: CityObjectXML, parent: etree._Element, field: str):
    text = xml._get_codespace_attribute(f"uro:{field}", parent=parent)
    return _parse_float(text) if text else None


def get_river_flooding_risks(xml: CityObjectXML, *, include_rank=False):
    risks = {}
    for result in _river_attributes(xml):
        description = xml._get_codespace_attribute("uro:description", parent=result)
        risk = {
            "depth": _measure(xml, result, "depth"),
            "duration": _measure(xml, result, "duration"),
            "adminType": xml._get_codespace_attribute("uro:adminType", parent=result),
            "scale": xml._get_codespace_attribute("uro:scale", parent=result),
        }
        if include_rank:
            risk["rank"] = xml._get_codespace_attribute("uro:rank", parent=result)
        risks[description] = risk
    return risks or None


def get_river_flooding_depth(xml: CityObjectXML) -> float | None:
    for result in _river_attributes(xml):
        if result.find("uro:depth", xml.nsmap) is not None:
            return _measure(xml, result, "depth")
    return None


def get_river_flooding_duration(xml: CityObjectXML) -> float | None:
    for result in _river_attributes(xml):
        if result.find("uro:duration", xml.nsmap) is not None:
            return _measure(xml, result, "duration")
    return None


def get_districts_and_zones_type(xml: CityObjectXML) -> str | None:
    el = xml.find(
        "./uro:buildingDetailAttribute",
        xml.nsmap,
    )

    if el is None:
        return None

    # TODO:
    # ".//uro:urbanPlanType", # "都市計画区域" など
    # ".//uro:areaClassificationType",  # "市街化区域" など

    # 都市計画法第8条第3項第1号に定める地域地区（及び用途地域）の区分
    result = xml._get_codespace_attribute(
        "./uro:BuildingDetailAttribute/uro:districtsAndZonesType", parent=el
    )

    return result


def get_address(xml: CityObjectXML) -> dict | None:
    el = xml.find("./bldg:address", xml.nsmap)

    if el is None:
        return None

    result = el.find(".//xAL:LocalityName", xml.nsmap)

    if result is None:
        return None

    locality_name = result.text

    addr = {
        "locality_name": locality_name,
    }

    return addr


def building_attributes(xml: CityObjectXML) -> dict:
    """Keep the building ID even when missing, omit absent optional attributes."""
    optional = {
        "measured_height": get_measured_height(xml),
        "year_of_construction": get_year_of_construction(xml),
        "storeys_above_ground": get_storeys_above_ground(xml),
        "storeys_below_ground": get_storeys_below_ground(xml),
        "name": get_name(xml),
        "usage": get_usage(xml),
        "district_plan": get_district_plan(xml),
        "river_flooding_risk": get_river_flooding_risks(xml),
        "districts_and_zones_type": get_districts_and_zones_type(xml),
    }
    return {
        "building_id": get_building_id(xml),
        **{k: v for k, v in optional.items() if v is not None},
    }


def feature_attributes(xml: CityObjectXML) -> dict:
    """Common top-level labels in land use, planning and waterbody features."""
    result = {}
    for child in xml.tree.iterchildren(tag=etree.Element):
        name = etree.QName(child).localname
        if name in {
            "name",
            "class",
            "function",
            "usage",
            "prefecture",
            "city",
            "species",
            "surfaceMaterial",
            "validFrom",
            "validTo",
            "custodian",
            "areaClassification",
            "notificationNumber",
            "finalNotificationDate",
            "finalNotificationNumber",
            "specificUsage",
            "height",
            "averageHeight",
            "trunkDiameter",
            "crownDiameter",
            "area",
        }:
            value = xml.value(child)
            if value is None and child.get("codeSpace"):
                value = child.text
            if value and name in {
                "height",
                "averageHeight",
                "trunkDiameter",
                "crownDiameter",
                "area",
            }:
                value = _parse_float(value)
            if value is not None and value != "0001-01-01":
                key = "".join("_" + c.lower() if c.isupper() else c for c in name)
                result[key] = value
    risks = get_river_flooding_risks(xml, include_rank=True)
    if risks:
        result["river_flooding_risk"] = risks
    return result


def point_clouds(xml: CityObjectXML) -> list[dict]:
    """PLATEAU 5.x Annex V. Preserve source coordinates and external links as data."""
    clouds = []
    for cloud in xml.iterfind("uro:pointCloud/uro:PointCloud", xml.nsmap):
        data = {"id": cloud.get(f"{{{xml.nsmap['gml']}}}id")}
        for name in ("mimeType", "pointFile", "pointFileSrsName"):
            value = xml._get_codespace_attribute(f"uro:{name}", parent=cloud)
            if value is not None:
                data[name] = value
        spec = cloud.find(
            "uro:pointCloudSpecAttribute/uro:PointCloudSpecAttribute", xml.nsmap
        )
        if spec is not None:
            data["spec"] = {
                etree.QName(field).localname: xml.value(field)
                for field in spec.iterchildren(tag=etree.Element)
            }
        points = []
        for pos in cloud.iterfind("uro:points/gml:MultiPoint//gml:pos", xml.nsmap):
            if pos.text:
                points.append(tuple(map(float, pos.text.split())))
        if points:
            data["points"] = points
            data.setdefault("pointFileSrsName", "EPSG:6697")
        clouds.append(data)
    return clouds


def child_attributes(xml: CityObjectXML, paths: tuple[str, ...]) -> list[dict]:
    result = []
    for path in paths:
        for child in xml.iterfind(path + "/*", xml.nsmap):
            wrapped = CityObjectXML(
                child, nsmap=xml.nsmap, codelist_map=xml.codelist_map
            )
            kind = etree.QName(child).localname
            attributes = (
                building_attributes(wrapped)
                if kind == "BuildingPart"
                else feature_attributes(wrapped)
            )
            result.append(
                {
                    "id": child.get(f"{{{xml.nsmap['gml']}}}id"),
                    "type": kind,
                    **attributes,
                }
            )
    return result


def disaster_risks(xml: CityObjectXML) -> list[dict]:
    """Keep all scenarios, including repeated descriptions at different scales."""
    result = []
    for wrapper in xml.tree.iterchildren(tag=etree.Element):
        if not wrapper.tag.endswith(("DisasterRiskAttribute", "floodingRiskAttribute")):
            continue
        for hazard in wrapper.iterchildren(tag=etree.Element):
            kind = etree.QName(hazard).localname
            if not kind.endswith("RiskAttribute"):
                continue
            risk = {"type": kind}
            for attr in hazard.iterchildren(tag=etree.Element):
                key = etree.QName(attr).localname
                value = xml.value(attr)
                if value is None and attr.get("codeSpace"):
                    value = attr.text
                if key in {"depth", "duration"} and value:
                    value = _parse_float(value)
                risk[key] = value
            result.append(risk)
    return result
