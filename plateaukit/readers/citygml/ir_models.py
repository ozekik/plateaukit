"""CityGML intermediate representation shared by readers, transforms and writers."""

from dataclasses import dataclass
from typing import Any, TypeAlias, TypedDict

Point: TypeAlias = tuple[float, float, float]
Ring: TypeAlias = list[Point]
Surface: TypeAlias = list[Ring]
# Writers may replace coordinates with integer indices before serialization.
Boundary: TypeAlias = Point | int | list["Boundary"]


class SurfaceSemantics(TypedDict):
    surfaces: list[dict[str, str]]
    values: list[int]


@dataclass
class IRGeometry:
    type: str
    lod: str
    boundaries: list[Boundary]
    semantics: SurfaceSemantics | None = None


@dataclass
class IRCityObject:
    type: str
    id: str | None
    geometry: list[IRGeometry]
    attributes: dict[str, Any] | None = None


@dataclass
class Building(IRCityObject):
    address: dict | None = None


@dataclass
class IRMetadata:
    epsg: int


@dataclass
class IRDocument:
    metadata: IRMetadata | None
    city_objects: list[IRCityObject]
