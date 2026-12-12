import re
import warnings
from collections.abc import Iterator
from typing import BinaryIO

import pyproj
from lxml import etree

from plateaukit.readers.citygml.constants import default_nsmap
from plateaukit.readers.citygml.ir_models import IRCityObject, IRDocument
from plateaukit.readers.citygml.parsers.city_object_parser import (
    PLATEAUCityObjectParser,
)
from plateaukit.readers.citygml.parsers.codelist_parser import CodelistParser


class CityGMLParser:
    pass


class PLATEAUCityGMLParser(CityGMLParser):
    """Stream CityGML members in document order, using the requested target CRS."""

    def __init__(
        self,
        target_epsg: int = 4326,
        codelist_file_map: dict[str, BinaryIO] | None = None,
    ):
        self.target_epsg = target_epsg
        self.codelist_file_map = codelist_file_map

    def _get_epsg_code(self, infile: BinaryIO) -> str:
        tag = f"{{{default_nsmap['gml']}}}boundedBy"
        for _, el in etree.iterparse(infile, events=("end",), tag=tag):
            envelope = el.find("gml:Envelope", default_nsmap)
            if envelope is None:
                continue
            srs_name = envelope.get("srsName")
            if not srs_name:
                break
            match = re.match(
                r"https?://www\.opengis\.net/def/crs/EPSG/0/(\d+)", srs_name
            )
            if not match:
                raise ValueError("Failed to parse EPSG code")
            infile.seek(0)
            return match.group(1)
        raise ValueError("EPSG code not found")

    def _get_nsmap(self, infile: BinaryIO) -> dict[str, str]:
        _, root = next(etree.iterparse(infile, events=("start",)))
        infile.seek(0)
        return root.nsmap

    def _object_parser(self, infile: BinaryIO) -> PLATEAUCityObjectParser:
        transformer = pyproj.Transformer.from_crs(
            self._get_epsg_code(infile), self.target_epsg
        )
        parser = CodelistParser()
        codelists = {}
        for path, file in (self.codelist_file_map or {}).items():
            if file.seekable():
                file.seek(0)
            codelists[path] = parser.parse(file)
        return PLATEAUCityObjectParser(
            transformer=transformer,
            nsmap=self._get_nsmap(infile),
            codelist_map=codelists,
        )

    def iterparse(
        self, infile: BinaryIO, selection: list[str] | None = None
    ) -> Iterator[IRCityObject]:
        yield from self._members(infile, selection, match_building_id=False)

    def _members(
        self, infile: BinaryIO, selection: list[str] | None, *, match_building_id: bool
    ) -> Iterator[IRCityObject]:
        parser = self._object_parser(infile)
        tag = f"{{{parser.nsmap['core']}}}cityObjectMember"
        try:
            for _, member in etree.iterparse(infile, events=("end",), tag=tag):
                try:
                    element = next(member.iterchildren(tag=etree.Element), None)
                    if element is None:
                        continue
                    obj = parser.parse(element)
                except Exception as exc:  # noqa: BLE001 - isolate failures to one CityGML member
                    warnings.warn(str(exc), stacklevel=2)
                    continue
                finally:
                    # Release malformed and filtered members as well as successful ones.
                    member.clear()
                    while member.getprevious() is not None:
                        del member.getparent()[0]

                if (
                    selection
                    and obj.id not in selection
                    and (
                        not match_building_id
                        or (obj.attributes or {}).get("building_id") not in selection
                    )
                ):
                    continue
                yield obj
        finally:
            if not infile.closed:
                infile.seek(0)

    def parse(self, infile: BinaryIO, selection: list[str] | None = None) -> IRDocument:
        objects = self._members(infile, selection, match_building_id=True)
        return IRDocument(metadata=None, city_objects=list(objects))
