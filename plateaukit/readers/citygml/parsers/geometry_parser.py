import pyproj
from lxml import etree

from plateaukit import utils
from plateaukit.readers.citygml.constants import default_nsmap
from plateaukit.readers.citygml.ir_models import IRGeometry, Point, Surface

MAPLIBRE_SCALE_FACTOR = 10000000
MERCATOR_HALF_WORLD_LENGTH = 20037508.342789243906736373901367187500


Vector3 = Point

# Property order is significant for downstream LOD selection and exports.
GEOMETRY_PROPERTIES = {
    default_nsmap["bldg"]: (
        "lod0RoofEdge",
        "lod0FootPrint",
        "lod1Solid",
        "lod2MultiSurface",
    ),
    default_nsmap["tran"]: ("lod1MultiSurface",),
    default_nsmap["brid"]: ("lod1Solid", "lod2MultiSurface"),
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
        polygon = (
            "gml:Triangle" if type == "Triangle" else "gml:surfaceMember/gml:Polygon"
        )
        path = f".//{polygon}/gml:exterior/gml:LinearRing/gml:posList"

        parsed = []

        for result in root.iterfind(path, default_nsmap):
            # TODO: Handle cases where result.text is None
            text = result.text.strip()
            poslist = map(float, text.split(" "))

            chunked = list(utils.chunker(poslist, 3))

            if self.maplibre and self.transformer:
                chunked = list(self.transformer.itransform(chunked))
                chunked = self._adjust_mercator_to_maplibre(chunked)
            elif self.transformer:
                chunked = list(self.transformer.itransform(chunked))

            surface = [chunked]
            parsed.append(surface)

        return parsed

    def _geometry(self, element: etree._Element, prop: str) -> IRGeometry:
        if prop == "tin":
            triangles = self.extract_chunked_poslists(element, type="Triangle")
            boundaries = [[ring[:3] for ring in surface] for surface in triangles]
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
        for prop in GEOMETRY_PROPERTIES.get(ns, ()):
            element = root.find(f"{{{ns}}}{prop}")
            if element is not None:
                geometries.append(self._geometry(element, prop))

        if ns in (default_nsmap["bldg"], default_nsmap["brid"]):
            for bound in root.iterfind(f"{{{ns}}}boundedBy"):
                element = bound.find(f".//{{{ns}}}lod2MultiSurface")
                if element is not None:
                    geometries.append(self._geometry(element, "lod2MultiSurface"))
        if ns == default_nsmap["dem"]:
            path = "dem:reliefComponent/dem:TINRelief/dem:tin"
            for element in root.iterfind(path, default_nsmap):
                geometries.append(self._geometry(element, "tin"))
        return geometries
