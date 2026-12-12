import pyproj
from lxml import etree

from plateaukit.readers.citygml.constants import default_nsmap
from plateaukit.readers.citygml.ir_models import IRGeometry, Point, Surface
from plateaukit.readers.citygml.parsers.namespaces import IUR, WATER

MAPLIBRE_SCALE_FACTOR = 10000000
MERCATOR_HALF_WORLD_LENGTH = 20037508.342789243906736373901367187500


Vector3 = Point

# Property order is significant for downstream LOD selection and exports.
SURFACE_PROPERTIES = tuple(f"lod{n}MultiSurface" for n in range(5))
GEOMETRY_PROPERTIES = {
    default_nsmap["bldg"]: (
        "lod0RoofEdge",
        "lod0FootPrint",
        "lod1Solid",
        "lod2Solid",
        "lod3Solid",
        *SURFACE_PROPERTIES,
    ),
    default_nsmap["tran"]: SURFACE_PROPERTIES,
    default_nsmap["brid"]: ("lod1Solid", "lod2Solid", "lod3Solid", *SURFACE_PROPERTIES),
    default_nsmap["luse"]: SURFACE_PROPERTIES,
    WATER: SURFACE_PROPERTIES,
}


class GeometryParser:
    """A parser for CityGML geometries.

    Attributes:
        transformer: A pyproj.Transformer instance.
        maplibre: Whether to use MapLibre scale factor.
    """

    transformer: pyproj.Transformer | None
    maplibre: bool

    def __init__(
        self, transformer: pyproj.Transformer | None = None, maplibre: bool = False
    ):
        self.transformer = transformer
        self.maplibre = maplibre

    def _transform(
        self,
        vertices: list[Point],
        scale: Vector3 = (1, 1, 1),
        translate: Vector3 = (0, 0, 0),
    ) -> list[Point]:

        transformed = []

        for vertex in vertices:
            x, y, z = vertex
            nx = (x * scale[0]) + translate[0]
            ny = (y * scale[1]) + translate[1]
            nz = (z * scale[2]) + translate[2]
            transformed.append((nx, ny, nz))

        return transformed

    def _adjust_mercator_to_maplibre(self, vertices):
        xy = -(0.5 * MAPLIBRE_SCALE_FACTOR) / MERCATOR_HALF_WORLD_LENGTH
        z = 0.5 * MAPLIBRE_SCALE_FACTOR / MERCATOR_HALF_WORLD_LENGTH
        scale = (xy, xy, z)

        transformed = self._transform(
            vertices,
            scale=scale,
            translate=(
                0.5 * MAPLIBRE_SCALE_FACTOR,
                0.5 * MAPLIBRE_SCALE_FACTOR,
                0,
            ),
        )

        return transformed

    def extract_chunked_poslists(
        self, root: etree._Element, type="surfaceMember"
    ) -> list[Surface]:
        path = (
            ".//gml:Triangle"
            if type == "Triangle"
            else ".//gml:surfaceMember/gml:Polygon"
        )
        parsed = []
        for polygon in root.iterfind(path, default_nsmap):
            surface = []
            for role in ("exterior", "interior"):
                ring_path = f"gml:{role}/gml:LinearRing/gml:posList"
                for result in polygon.iterfind(ring_path, default_nsmap):
                    if not result.text:
                        continue
                    values = map(float, result.text.split())
                    ring = list(zip(values, values, values, strict=True))
                    if self.transformer and ring:
                        ring = list(self.transformer.itransform(ring))
                        if self.maplibre:
                            ring = self._adjust_mercator_to_maplibre(ring)
                    if ring:
                        surface.append(ring)
                if not surface:
                    break
            if surface:
                parsed.append(surface)
        return parsed

    def _geometry(self, element: etree._Element, prop: str) -> IRGeometry:
        if prop == "tin":
            boundaries = self.extract_chunked_poslists(element, type="Triangle")
            kind, lod = "CompositeSurface", "1"
        else:
            surfaces = self.extract_chunked_poslists(element)
            solid = prop.endswith("Solid")
            boundaries = [surfaces] if solid else surfaces
            kind, lod = "Solid" if solid else "MultiSurface", prop[3]
        return IRGeometry(
            type=kind,
            lod=lod,
            boundaries=boundaries,
            semantics={
                "surfaces": [{"type": f"+{prop}"}],
                "values": [0] * len(boundaries),
            },
        )

    def parse(self, root: etree._Element) -> list[IRGeometry]:
        ns = etree.QName(root).namespace
        geometries = []
        properties = GEOMETRY_PROPERTIES.get(ns, ())
        if ns and ns.startswith(IUR + "urf/"):
            properties = SURFACE_PROPERTIES
        for prop in properties:
            element = root.find(f"{{{ns}}}{prop}")
            if element is not None:
                geometry = self._geometry(element, prop)
                # A solid can be a set of xlinks to boundedBy surfaces.
                if geometry.boundaries and geometry.boundaries[0]:
                    geometries.append(geometry)

        if ns in (default_nsmap["bldg"], default_nsmap["brid"]):
            for bound in root.iterfind(f"{{{ns}}}boundedBy"):
                for prop in (
                    "lod2MultiSurface",
                    "lod3MultiSurface",
                    "lod4MultiSurface",
                ):
                    element = bound.find(f".//{{{ns}}}{prop}")
                    if element is not None:
                        geometries.append(self._geometry(element, prop))
        if ns == default_nsmap["dem"]:
            path = "dem:reliefComponent/dem:TINRelief/dem:tin"
            for element in root.iterfind(path, default_nsmap):
                geometries.append(self._geometry(element, "tin"))
        return geometries
