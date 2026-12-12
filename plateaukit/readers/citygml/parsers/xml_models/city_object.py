import warnings

from lxml import etree

from plateaukit.readers.citygml.parsers.codelist_parser import Codelists


class CityObjectXML:
    """An XML element plus its namespace and codeSpace lookup context."""

    def __init__(
        self,
        el: etree._Element,
        *,
        nsmap: dict[str, str],
        codelist_map: Codelists | dict[str, dict[str, str]] | None = None,
    ):
        self.tree = el
        self.nsmap = nsmap
        self.codelist_map = (
            codelist_map
            if isinstance(codelist_map, Codelists)
            else Codelists(codelist_map or {})
        )

    def _get_codespace_attribute(
        self, xpath: str, parent: etree._Element | None = None
    ) -> str | None:
        root = self.tree if parent is None else parent
        element = root.find(xpath, self.nsmap)
        return self.value(element)

    def value(self, element: etree._Element | None) -> str | None:
        if element is None or element.text is None or element.text.strip() == "Null":
            return None
        path = element.get("codeSpace")
        if path is None:
            return element.text
        return self.codelist_map.lookup(path, element.text)

    def get_gml_id(self) -> str | None:
        object_id = self.tree.get(f"{{{self.nsmap['gml']}}}id")
        if object_id is None:
            warnings.warn("gml:id not found", stacklevel=2)
        return object_id

    def find(self, *args, **kwargs):
        return self.tree.find(*args, **kwargs)

    def iterfind(self, *args, **kwargs):
        return self.tree.iterfind(*args, **kwargs)
