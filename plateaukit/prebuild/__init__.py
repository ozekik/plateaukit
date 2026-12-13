import tempfile
from pathlib import Path
from typing import Literal

from rich import get_console

from plateaukit.config import Config
from plateaukit.constants import EXPORT_TYPES
from plateaukit.core.dataset import load_dataset
from plateaukit.logger import logger
from plateaukit.readers.citygml.source import DatasetSource

from ._cityobjectsdb import _prebuild_cityobjects_db
from ._dem import _prebuild_dem
from ._provenance import provenance, register_products
from ._storage import write_layer

_supported_types = frozenset(EXPORT_TYPES)


def _generate_layers(dataset_id, layers, directory, split):
    dataset = load_dataset(dataset_id)
    for layer in layers:
        dataset.to_geojson(
            directory / f"{dataset_id}.{layer}.geojsonl",
            types=[layer],
            altitude=False,
            include_object_type=True,
            seq=True,
            split=split,
            progress_messages={"description": f"Generating GeoJSONSeq files: {layer}"},
        )


def _persist_layers(dataset_id, layers, directory, data_dir, format):
    if format == "gpkg":
        destination = data_dir / f"{dataset_id}.gpkg"
        write_layer(directory, "bldg", destination)
        return str(destination)

    paths = {}
    for layer in layers:
        # Keep the historical building file name.
        stem = dataset_id if layer == "bldg" else f"{dataset_id}.{layer}"
        destination = data_dir / f"{stem}.parquet"
        write_layer(directory, layer, destination)
        paths[layer] = str(destination)
    return paths


def prebuild(
    dataset_id: str,
    *,
    split: int = 10,
    simple_output=False,
    format: Literal["gpkg", "parquet"] = "parquet",
    types=["bldg"],  # noqa: B006 - preserve public default without mutating it
    prebuild_cityobjects: bool = True,
) -> None:
    """Prebuild a PLATEAU dataset for PlateauKit."""

    console = get_console()

    if not dataset_id:
        raise ValueError("Missing argument: dataset_id")

    unsupported = set(types) - _supported_types
    if unsupported:
        raise ValueError(f"Unsupported types: {unsupported}")
    if format not in ("parquet", "gpkg"):
        raise ValueError(f"Invalid format: {format}")
    if format == "gpkg" and list(types) != ["bldg"]:
        raise NotImplementedError("GeoPackage mode supports `bldg` type only.")

    config = Config()
    record = config.datasets[dataset_id]
    source = provenance(record)
    options = {
        "types": list(types),
        "split": split,
        "format": format,
        "prebuild_cityobjects": prebuild_cityobjects,
    }
    data_dir = Path(config.data_dir)
    layers = [name for name in types if name != "dem"]
    if layers:
        try:
            import pyogrio  # noqa: F401
        except ImportError:
            raise ImportError(
                "Non-DEM prebuild requires pyogrio. Install it with `pip install pyogrio`."
            ) from None

    outputs = {}
    with tempfile.TemporaryDirectory() as tdir:
        logger.debug(f"Temporary directory: {tdir}")
        directory = Path(tdir)
        _generate_layers(dataset_id, layers, directory, split)

        if layers and prebuild_cityobjects:
            path = str(data_dir / f"{dataset_id}.cityobjects.parquet")
            _prebuild_cityobjects_db(
                dataset_id, path, types=layers, tmpdir=tdir, split=split
            )
            outputs["cityobjects"] = path
        if "dem" in types:
            path = str(data_dir / f"{dataset_id}.dem.parquet")
            if not record.get("citygml"):
                raise RuntimeError("Missing CityGML data")
            dem_source = DatasetSource.from_path(record["citygml"], ["dem"], dataset_id)
            with console.status("Writing terrain GeoParquet..."):
                _prebuild_dem(dem_source, path)
            outputs["dem"] = path

        display_name = "GeoPackage files" if format == "gpkg" else "Parquet files"
        with console.status(f"Writing {display_name}..."):
            if layers:
                outputs[format] = _persist_layers(
                    dataset_id, layers, directory, data_dir, format
                )
            register_products(record, outputs, source, options)
            config.save()
        console.print(f"Writing {display_name}... [green]Done")
