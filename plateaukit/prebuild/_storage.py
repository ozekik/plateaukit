"""Persist prebuilt layers independently of the dataset registry."""

from pathlib import Path

import geopandas as gpd
import pandas as pd


def _read_parts(directory: Path, layer: str):
    for path in directory.glob(f"*.{layer}.*geojsonl"):
        if path.stat().st_size == 0:
            continue
        try:
            yield gpd.read_file(path)
        except Exception as exc:
            raise RuntimeError(f"Failed to read {path}") from exc


def _frame(directory: Path, layer: str):
    frames = list(_read_parts(directory, layer))
    if not frames:
        raise RuntimeError("Data is empty")
    frame = pd.concat(frames, ignore_index=True)
    if layer == "dem":
        return frame.drop(columns=["gmlId", "type"]).explode(
            column="geometry", ignore_index=True
        )

    centroid = frame.to_crs(3857).centroid.to_crs(4326)
    frame["longitude"] = centroid.x
    frame["latitude"] = centroid.y
    return frame


def write_layer(directory: Path, layer: str, destination: Path):
    frame = _frame(directory, layer)
    if destination.suffix == ".gpkg":
        from pyogrio import write_dataframe

        write_dataframe(frame, destination, driver="GPKG")
    else:
        # Preserve row labels when a query reads only matching row groups.
        frame.to_parquet(
            destination,
            compression="zstd",
            index=True,
            row_group_size=4096,
            write_covering_bbox="bbox" not in frame.columns,
        )
