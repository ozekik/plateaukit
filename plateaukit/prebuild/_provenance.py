"""Track prebuilt products without invalidating older registries on read."""

import hashlib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

PRODUCTS = ("parquet", "gpkg", "cityobjects", "dem")
SCHEMA_VERSION = 1

try:
    TOOL_VERSION = version("plateaukit")
except PackageNotFoundError:
    TOOL_VERSION = "source"


def _signature(path):
    path = Path(path)
    stat = path.stat()
    return [str(path), stat.st_size, stat.st_mtime_ns]


def _source_signature(path):
    source = Path(path)
    if not source.is_dir():
        return _signature(source)
    digest = hashlib.sha256()
    for directory, pattern in (("udx", "*.gml"), ("codelists", "*.xml")):
        for item in sorted((source / directory).rglob(pattern)):
            digest.update(repr(_signature(item)).encode())
    return [str(source), digest.hexdigest()]


def _output_signature(output):
    if isinstance(output, dict):
        return {layer: _signature(path) for layer, path in output.items()}
    return _signature(output)


def provenance(record):
    if not record.get("citygml"):
        return None
    return {
        "source": _source_signature(record["citygml"]),
        "spec": record.get("_spec", "2"),
        "resource": record.get("_resource_id"),
        "schema": SCHEMA_VERSION,
        "plateaukit": TOOL_VERSION,
    }


def register_products(record, outputs, source, options):
    if source is not None:
        if source != provenance(record):
            raise RuntimeError("CityGML source changed during prebuild")
        metadata = {
            product: {
                **source,
                "options": options,
                "output": _output_signature(output),
            }
            for product, output in outputs.items()
        }
        record.setdefault("_prebuild", {}).update(metadata)
    record.update(outputs)


def prebuild_status(record, *, options=None):
    """Return per-product freshness. Legacy files remain usable without metadata."""
    try:
        current = provenance(record) if record.get("_prebuild") else None
    except OSError:
        current = None
    result = {}
    for product in PRODUCTS:
        if product not in record:
            continue
        saved = record.get("_prebuild", {}).get(product)
        if not saved:
            result[product] = "unknown"
            continue
        try:
            signature = _output_signature(record[product])
        except OSError:
            result[product] = "stale"
            continue
        if (
            current is None
            or any(saved.get(key) != value for key, value in current.items())
            or signature != saved.get("output")
            or any(saved["options"].get(k) != v for k, v in (options or {}).items())
        ):
            result[product] = "stale"
        else:
            result[product] = "current"
    return result
