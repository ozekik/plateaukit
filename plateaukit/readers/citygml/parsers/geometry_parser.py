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
        self._triangles: dict[etree._Element, list[Surface]] = {}

    def consume_triangle(self, element: etree._Element) -> None:
        """Keep only parsed rings until the enclosing TIN member is emitted."""
        tin = next(element.iterancestors(f"{{{default_nsmap['dem']}}}tin"), None)
        if tin is None:
            return
        surfaces = self._triangles.setdefault(tin, [])
        try:
            pos = element.find("gml:exterior/gml:LinearRing/gml:posList", default_nsmap)
            if pos is not None and pos.text:
                ring = self._coordinates(pos.text)
                if ring:
                    surfaces.append([ring])
        finally:
            element.clear()
            while element.getprevious() is not None:
                del element.getparent()[0]

    def reset_triangles(self) -> None:
        self._triangles.clear()

    def _coordinates(self, text: str) -> list[Point]:
        values = map(float, text.split())
        points = list(zip(values, values, values, strict=True))
        if self.transformer and points:
            points = list(self.transformer.itransform(points))
            if self.maplibre:
                points = self._adjust_mercator_to_maplibre(points)
        return points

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
                    ring = self._coordinates(result.text)
                    if ring:
                        surface.append(ring)
                if not surface:
                    break
            if surface:
                parsed.append(surface)
        return parsed

    def _geometry(self, element: etree._Element, prop: str) -> IRGeometry:
        if prop == "tin":
            boundaries = self._triangles.pop(element, None)
            if boundaries is None:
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
            boundaries = root.iterfind(f"{{{ns}}}boundedBy/*")
            geometries.extend(self._thematic_surfaces(boundaries, ns))
            parts = root.iterfind(
                "bldg:consistsOfBuildingPart/bldg:BuildingPart", default_nsmap
            )
            for part in parts:
                geometries.extend(self.parse(part))
        elif ns == default_nsmap["tran"]:
            # Road surfaces often reference the geometry stored on traffic areas.
            areas = root.iterchildren(
                f"{{{ns}}}trafficArea", f"{{{ns}}}auxiliaryTrafficArea"
            )
            children = (
                child
                for area in areas
                for child in area.iterchildren(tag=etree.Element)
            )
            for geom in self._thematic_surfaces(children, ns):
                if not any(existing.lod == geom.lod for existing in geometries):
                    geometries.append(geom)
        elif ns in (default_nsmap["frn"], default_nsmap["veg"]):
            geometries.extend(self._feature_geometry(root))
        if ns == default_nsmap["dem"]:
            path = "dem:reliefComponent/dem:TINRelief/dem:tin"
            for element in root.iterfind(path, default_nsmap):
                geometries.append(self._geometry(element, "tin"))
        return geometries

    def _thematic_surfaces(self, features, ns: str) -> list[IRGeometry]:
        """Group wall, roof and traffic areas by LOD without duplicating xlink shells."""
        by_lod = {}
        for feature in features:
            kind = etree.QName(feature).localname
            for element in feature.iterchildren(tag=etree.Element):
                prop = etree.QName(element)
                if prop.namespace != ns or prop.localname not in SURFACE_PROPERTIES:
                    continue
                surfaces = self.extract_chunked_poslists(element)
                if not surfaces:
                    continue
                lod = prop.localname[3]
                if lod not in by_lod:
                    by_lod[lod] = IRGeometry(
                        "MultiSurface", lod, [], {"surfaces": [], "values": []}
                    )
                geom = by_lod[lod]
                geom.boundaries.extend(surfaces)
                semantics = geom.semantics
                label = {"type": kind}
                if label not in semantics["surfaces"]:
                    semantics["surfaces"].append(label)
                index = semantics["surfaces"].index(label)
                semantics["values"].extend([index] * len(surfaces))
        return list(by_lod.values())

    def _feature_geometry(self, root):
        """City furniture and vegetation carry point, curve or solid geometry."""
        properties = list(root.iterchildren(tag=etree.Element))
        properties.extend(root.iterfind("./*/{*}DmGeometricAttribute/{*}lod0Geometry"))
        for prop in properties:
            name = etree.QName(prop).localname
            if not (name.startswith("lod") and name[3:4].isdigit()):
                continue
            lod = name[3]
            solids = list(prop.iterfind(".//gml:Solid", default_nsmap))
            if solids:
                for solid in solids:
                    surfaces = self.extract_chunked_poslists(solid)
                    if surfaces:
                        yield IRGeometry("Solid", lod, [surfaces])
                continue
            surfaces = self.extract_chunked_poslists(prop)
            if surfaces:
                yield IRGeometry("MultiSurface", lod, surfaces)
                continue
            points = [
                point
                for pos in prop.iterfind(".//gml:Point/gml:pos", default_nsmap)
                if pos.text
                for point in self._coordinates(pos.text)
            ]
            if points:
                yield IRGeometry("MultiPoint", lod, points)
            lines = [
                self._coordinates(pos.text)
                for pos in prop.iterfind(".//gml:LineString/gml:posList", default_nsmap)
                if pos.text
            ]
            if lines:
                yield IRGeometry("MultiLineString", lod, lines)
