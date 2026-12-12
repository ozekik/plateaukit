"""Read prebuilt layers, including older single-file dataset records."""

from collections.abc import Mapping
from typing import Literal

import geopandas as gpd


def read_layers(
    record: Mapping,
    format: Literal["parquet", "gpkg"],
    object_types: list[str] | None,
) -> dict[str, gpd.GeoDataFrame]:
    if format not in ("parquet", "gpkg"):
        raise ValueError("Invalid format")

    paths = record.get("parquet")
    if format == "parquet" and paths is not None:
        if isinstance(paths, str):
            paths = {"bldg": paths}
        return {
            name: gpd.read_parquet(path)
            for name, path in paths.items()
            if not object_types or name in object_types
        }

    # Legacy datasets may have only a GeoPackage.
    if not record.get("gpkg"):
        raise RuntimeError(
            "Missing a prebuilt dataset; Please run `plateaukit prebuild <dataset_id>` first"
        )
    try:
        from pyogrio import read_dataframe
    except ImportError:
        raise ImportError(
            "Package `pyogrio` is required. Please install it using `pip install pyogrio`."
        ) from None
    return {"bldg": read_dataframe(record["gpkg"])}
