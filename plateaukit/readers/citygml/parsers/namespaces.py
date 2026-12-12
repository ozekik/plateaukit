"""Resolve XML namespaces by URI, independent of local prefixes."""

from plateaukit.readers.citygml.constants import default_nsmap

IUR = "https://www.geospatial.jp/iur/"
WATER = "http://www.opengis.net/citygml/waterbody/2.0"


def namespaces(declared: dict) -> dict[str, str]:
    # The PLATEAU product version is distinct from the i-UR namespace version.
    # Fill absent optional namespaces so XPath simply returns no matching node.
    result = {**default_nsmap, "uro": IUR + "uro/3.2", "wtr": WATER}
    for key, uri in declared.items():
        if key and key not in result:
            result[key] = uri
        for prefix in ("uro", "urf"):
            if uri.startswith(IUR + prefix + "/"):
                result[prefix] = uri
    return result
