"""Read prebuilt layers, including older single-file dataset records."""

import json
import warnings
from collections.abc import Mapping
from typing import Literal

import geopandas as gpd


def _paths(record, object_types):
    paths = record.get("parquet")
    if isinstance(paths, str):
        paths = {"bldg": paths}
    return {
        name: path
        for name, path in (paths or {}).items()
        if not object_types or name in object_types
    }


def _check_version(record, kind):
    from plateaukit.prebuild._provenance import prebuild_status

    if prebuild_status(record).get(kind) == "stale":
        warnings.warn(
            f"Stale {kind} data. Run `plateaukit prebuild <dataset_id>` to refresh it.",
            UserWarning,
            stacklevel=3,
        )


def _covered(path):
    import pyarrow.parquet as pq

    metadata = pq.read_metadata(path)
    if metadata.num_row_groups <= 1:
        return False
    geo = json.loads((metadata.metadata or {}).get(b"geo", b"{}"))
    primary = geo.get("primary_column")
    return "bbox" in geo.get("columns", {}).get(primary, {}).get("covering", {})


def read_candidates(record, object_types, bbox):
    """Prefilter large covered layers on disk. Exact intersection follows in Area."""
    paths = _paths(record, object_types)
    if not paths or not all(_covered(path) for path in paths.values()):
        return None
    _check_version(record, "parquet")
    return {
        name: gpd.read_parquet(path, bbox=tuple(bbox)) for name, path in paths.items()
    }


def read_layers(
    record: Mapping,
    format: Literal["parquet", "gpkg"],
    object_types: list[str] | None,
) -> dict[str, gpd.GeoDataFrame]:
    if format not in ("parquet", "gpkg"):
        raise ValueError("Invalid format")

    if format == "parquet" and record.get("parquet") is not None:
        _check_version(record, "parquet")
        return {
            name: gpd.read_parquet(path)
            for name, path in _paths(record, object_types).items()
        }

    # Legacy datasets may have only a GeoPackage.
    if not record:
        raise RuntimeError(
            "Missing a prebuilt dataset. Dataset is not installed. "
            "Run `plateaukit install <dataset_id>` first."
        )
    if not record.get("gpkg"):
        raise RuntimeError(
            "Missing a prebuilt dataset; Please run `plateaukit prebuild <dataset_id>` first"
        )
    _check_version(record, "gpkg")
    try:
        from pyogrio import read_dataframe
    except ImportError:
        raise ImportError(
            "Package `pyogrio` is required. Please install it using `pip install pyogrio`."
        ) from None
    return {"bldg": read_dataframe(record["gpkg"])}
