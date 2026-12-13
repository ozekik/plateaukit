"""Batch PLATEAU TIN triangles directly into a single GeoParquet file."""

import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
import shapely
from lxml import etree
from pyproj import CRS, Transformer

from plateaukit.constants import default_nsmap

_BATCH_SIZE = 4096
_GML = default_nsmap["gml"]
_TRIANGLE = f"{{{_GML}}}Triangle"
_ENVELOPE = f"{{{_GML}}}Envelope"
_TIN = f"{{{default_nsmap['dem']}}}tin"
_POSLIST = "gml:exterior/gml:LinearRing/gml:posList"
_BBOX_NAMES = ("xmin", "ymin", "xmax", "ymax")


def _triangle_batches(infile):
    batch = np.empty((_BATCH_SIZE, 4, 3))
    fill = 0
    transformer = None
    for _, element in etree.iterparse(
        infile,
        events=("end",),
        tag=(_ENVELOPE, _TRIANGLE),
        no_network=True,
        resolve_entities=False,
    ):
        if element.tag == _ENVELOPE:
            if transformer is None:
                srs = element.get("srsName")
                dimension = element.get("srsDimension", "3")
                epsg = re.fullmatch(
                    r"(?:https?://www\.opengis\.net/def/crs/EPSG/0/|"
                    r"urn:ogc:def:crs:EPSG:[^:]*:|EPSG:)(\d+)",
                    srs or "",
                )
                if not epsg or dimension != "3":
                    raise ValueError("Expected an EPSG CRS and a 3D CityGML envelope")
                # Transform only the horizontal axes. Source heights are not
                # ellipsoidal heights merely because the output XY is WGS84.
                crs = CRS.from_epsg(int(epsg[1])).to_2d()
                transformer = Transformer.from_crs(crs, 4326)
            continue

        if next(element.iterancestors(_TIN), None) is not None:
            if transformer is None:
                raise ValueError("Missing the CityGML envelope CRS")
            pos = element.findtext(_POSLIST, namespaces=default_nsmap)
            coords = list(map(float, (pos or "").split()))
            if len(coords) != 12 or coords[:3] != coords[-3:]:
                raise ValueError("Expected a closed XYZ terrain triangle")
            batch[fill] = np.asarray(coords).reshape(4, 3)
            fill += 1

        element.clear()
        parent = element.getparent()
        while element.getprevious() is not None:
            del parent[0]
        if fill == len(batch):
            yield _wgs84(batch, transformer)
            fill = 0
    if fill:
        yield _wgs84(batch[:fill], transformer)


def _wgs84(batch, transformer):
    # Respect the source EPSG axis order, then store longitude/latitude as XY.
    lat, lon = transformer.transform(batch[:, :, 0], batch[:, :, 1], errcheck=True)
    return np.stack((lon, lat, batch[:, :, 2]), axis=-1)


def _schema(pa):
    bbox = pa.struct([(name, pa.float64()) for name in _BBOX_NAMES])
    geo = {
        "version": "1.1.0",
        "primary_column": "geometry",
        "columns": {
            "geometry": {
                "encoding": "WKB",
                "geometry_types": ["Polygon Z"],
                "crs": CRS.from_epsg(4326).to_json_dict(),
                "covering": {"bbox": {name: ["bbox", name] for name in _BBOX_NAMES}},
            }
        },
    }
    return pa.schema(
        [("geometry", pa.binary()), ("bbox", bbox)],
        metadata={b"geo": json.dumps(geo).encode()},
    )


def _record_batch(pa, schema, xyz):
    if not np.isfinite(xyz).all():
        raise ValueError("Terrain triangles must have finite XYZ coordinates")
    polygons = shapely.polygons(shapely.linearrings(xyz))
    if (shapely.area(polygons) <= 0).any():
        raise ValueError("Degenerate terrain triangle")
    lo, hi = xyz.min(axis=1), xyz.max(axis=1)
    bbox = pa.StructArray.from_arrays(
        [pa.array(v) for v in (lo[:, 0], lo[:, 1], hi[:, 0], hi[:, 1])],
        fields=list(schema.field("bbox").type),
    )
    return pa.RecordBatch.from_arrays(
        [pa.array(shapely.to_wkb(polygons, flavor="iso", output_dimension=3)), bbox],
        schema=schema,
    )


def _write_batches(pa, writer, schema, files, open_file):
    rows = 0
    for name in files:
        try:
            with open_file(name) as infile:
                for xyz in _triangle_batches(infile):
                    writer.write_batch(_record_batch(pa, schema, xyz))
                    rows += len(xyz)
        except (ValueError, etree.XMLSyntaxError) as exc:
            raise ValueError(f"{name}: {exc}") from exc
    return rows


def _prebuild_dem(source, outfile):
    import pyarrow as pa
    import pyarrow.parquet as pq

    outfile = Path(outfile)
    schema = _schema(pa)
    # Stage on the destination filesystem; a failed conversion must not
    # overwrite the previous DEM or leave a partially written file behind.
    with TemporaryDirectory(dir=outfile.parent) as tmpdir:
        staged = Path(tmpdir) / outfile.name
        with pq.ParquetWriter(staged, schema, compression="zstd") as writer:
            if source.archive is None:
                rows = _write_batches(
                    pa, writer, schema, source.files, lambda name: Path(name).open("rb")
                )
            else:
                with ZipFile(source.archive) as archive:
                    rows = _write_batches(
                        pa,
                        writer,
                        schema,
                        source.files,
                        lambda name: archive.open(name.lstrip("/")),
                    )
        if not rows:
            raise RuntimeError("No terrain triangles found in the CityGML source")
        staged.replace(outfile)
