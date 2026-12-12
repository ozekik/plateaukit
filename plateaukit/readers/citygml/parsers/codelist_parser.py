from lxml import etree

from plateaukit.readers.citygml.constants import default_nsmap


class CodelistParser:
    """Read code → label mappings from a GML dictionary."""

    def parse(self, infile) -> dict[str, str | None]:
        root = etree.parse(infile).getroot()
        result = {}
        for definition in root.iterfind(
            ".//gml:dictionaryEntry/gml:Definition", default_nsmap
        ):
            key = definition.find("gml:name", default_nsmap)
            if key is not None and key.text is not None:
                label = definition.find("gml:description", default_nsmap)
                result[key.text] = label.text if label is not None else None
        return result
