from lxml import etree

from plateaukit.readers.citygml.parsers.xml_models.city_object import CityObjectXML


def _parse_float(value: str) -> float | None:
    # SPEC: 値が不明な場合は-9999とする
    # https://www.mlit.go.jp/plateaudocument/toc4/toc4_01/toc4_01_05/toc4_01_05_07/
    if value == "-9999":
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
    try:
        path = "./uro:buildingIDAttribute/uro:BuildingIDAttribute/uro:buildingID"
        result = xml.find(path, xml.nsmap)
        value = result.text if result is not None else None
        assert value is not None
        return value
    except AssertionError:
        pass

    try:
        value = _get_string_attribute(xml, name="建物ID")
        assert value is not None
        return value
    except AssertionError:
        pass

    return None


def get_measured_height(xml: CityObjectXML) -> float | None:
    result = xml.find("./bldg:measuredHeight", xml.nsmap)
    value = result.text if result is not None else None
    value = _parse_float(value) if value is not None else None
    return value


def get_year_of_construction(xml: CityObjectXML) -> int | None:
    result = xml.find("./bldg:yearOfConstruction", xml.nsmap)
    value = result.text if result is not None else None
    value = _parse_int(value) if value is not None else None
    return value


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


def get_river_flooding_risks(xml: CityObjectXML):
    ## TODO: Include spec version in arguments
    ## v4 spec
    results = xml.iterfind(
        "./uro:bldgDisasterRiskAttribute/uro:RiverFloodingRiskAttribute",
        xml.nsmap,
    )
    if results is None:
        ## v3 spec
        results = xml.iterfind(
            "./uro:buildingDisasterRiskAttribute/uro:BuildingRiverFloodingRiskAttribute",
            xml.nsmap,
        )
    value = {}
    for result in results:
        description = xml._get_codespace_attribute("./uro:description", parent=result)

        # rank = xml._get_codespace_attribute("./uro:rank", parent=result)
        # rank_org = xml._get_codespace_attribute("./uro:rankOrg", parent=result)

        depth = result.find("./uro:depth", xml.nsmap)
        depth_text = depth.text if depth is not None else None
        depth = _parse_float(depth_text) if depth_text is not None else None

        duration = result.find("./uro:duration", xml.nsmap)
        duration_text = duration.text if duration is not None else None
        duration = _parse_float(duration_text) if duration_text is not None else None

        admin_type = xml._get_codespace_attribute("./uro:adminType", parent=result)

        scale = xml._get_codespace_attribute("./uro:scale", parent=result)

        value[description] = {
            # "rank": rank,
            # "rankOrg": rank_org,
            "depth": depth,
            "duration": duration,
            "adminType": admin_type,
            "scale": scale,
        }

    return value if value else None


def get_river_flooding_depth(xml: CityObjectXML) -> float | None:
    ## v4 spec
    result = xml.find(
        "./uro:bldgDisasterRiskAttribute/uro:RiverFloodingRiskAttribute/uro:depth",
        xml.nsmap,
    )
    if result is None:
        # v3 spec
        result = xml.find(
            "./uro:buildingDisasterRiskAttribute/uro:BuildingRiverFloodingRiskAttribute/uro:depth",
            xml.nsmap,
        )
    value = result.text if result is not None else None
    value = _parse_float(value) if value is not None else None
    return value


def get_river_flooding_duration(xml: CityObjectXML) -> float | None:
    ## v4 spec
    result = xml.find(
        "./uro:bldgDisasterRiskAttribute/uro:RiverFloodingRiskAttribute/uro:duration",
        xml.nsmap,
    )
    if result is None:
        # v3 spec
        result = xml.find(
            "./uro:buildingDisasterRiskAttribute/uro:BuildingRiverFloodingRiskAttribute/uro:duration",
            xml.nsmap,
        )
    value = result.text if result is not None else None
    value = _parse_float(value) if value is not None else None
    return value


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
