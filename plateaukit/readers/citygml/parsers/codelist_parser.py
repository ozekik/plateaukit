from typing import BinaryIO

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


def _relative_code_path(name: str) -> str:
    name = name.replace("\\", "/")
    while name.startswith(("./", "../")):
        name = name.split("/", 1)[1]
    return name


class Codelists:
    """Resolve document-relative paths and parse each referenced file once per dataset."""

    def __init__(
        self, labels: dict | None = None, *, files: dict[str, BinaryIO] | None = None
    ):
        self._labels = dict(labels or {})
        self._files = files or {}
        self._aliases: dict[str, str | None] = {}
        for path in self._labels.keys() | self._files.keys():
            key = _relative_code_path(path)
            # Suffixes are aliases only when unambiguous.
            self._aliases[key] = None if key in self._aliases else path

    def lookup(self, path: str, code: str) -> str | None:
        if path not in self._labels and path not in self._files:
            alias = self._aliases.get(_relative_code_path(path))
            if alias is None:
                return None
            path = alias
        if path not in self._labels:
            file = self._files[path]
            if file.seekable():
                file.seek(0)
            self._labels[path] = CodelistParser().parse(file)
        return self._labels[path].get(code)
