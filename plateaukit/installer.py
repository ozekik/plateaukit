from __future__ import annotations

import os
import sys
from os import PathLike
from pathlib import Path

from plateaukit.config import Config, _get_data_items, _sort_dataset_entry
from plateaukit.download import downloader
from plateaukit.download.catalog import catalog_status, require_dataset


def is_dataset_installed(dataset_id, format):
    return bool(Config().datasets.get(dataset_id, {}).get(format))


def list_installed_datasets():
    return list(Config().datasets)


def dataset_status(dataset_id: str, *, options=None):
    """Compare a local dataset with the bundled catalog and prebuild metadata."""
    from plateaukit.prebuild._provenance import prebuild_status

    record = Config().datasets.get(dataset_id)
    if not record:
        raise RuntimeError(f"Dataset '{dataset_id}' not found")
    return {
        **catalog_status(dataset_id, record),
        "prebuild": prebuild_status(record, options=options),
    }


def _check_installation(entry, city, format, force):
    dataset_id = city["dataset_id"]
    if not force and entry.get(format):
        raise RuntimeError(
            f'ERROR: Dataset "{dataset_id}" ({format}) is already installed'
        )

    # Records created before _spec was introduced used v2.
    if entry and (spec := entry.get("_spec", "2")) != city["spec"]:
        raise RuntimeError(
            f"Spec version mismatch: Installing v{city['spec']}, but v{spec} is already installed."
            f" Uninstall `{dataset_id}` first and try again."
        )


def _acquire(city, format, local, data_dir):
    if local:
        path = Path(local).resolve()
        if not path.exists():
            raise RuntimeError("Local file not found")
        return str(path)

    resource = city.get(format)
    if not resource:
        raise RuntimeError(
            f"Format '{format}' is not available for '{city['dataset_id']}'"
        )
    return downloader.download_resource(resource, dest=data_dir)


def install_dataset(
    dataset_id: str,
    format: str = "citygml",
    local: str | PathLike | None = None,
    force: bool = False,
):
    """Download and install PLATEAU datasets."""
    city = require_dataset(dataset_id)
    config = Config()
    entry = config.datasets.get(dataset_id, {})
    _check_installation(entry, city, format, force)
    path = _acquire(city, format, local, config.data_dir)
    updated = {**entry, "_spec": city["spec"], format: path}
    if format == "citygml":
        if local:
            updated.pop("_resource_id", None)
        else:
            updated["_resource_id"] = city["citygml"]
    config.datasets[dataset_id] = _sort_dataset_entry(updated)
    config.save()


def _filepaths(entry, formats):
    paths = []
    for format in formats:
        if format == "parquet":
            record = entry["parquet"]
            if isinstance(record, dict):
                paths.extend(record.values())
            elif isinstance(record, str):
                paths.append(record)
            else:
                raise RuntimeError("Invalid record for 'parquet'")
        else:
            path = entry.get(format)
            if not path:
                raise RuntimeError(f"Missing files in record for '{format}'")
            paths.append(path)
    return paths


def get_dataset_filepaths(dataset_id: str, formats: list[str]):
    return _filepaths(Config().datasets[dataset_id], formats)


def uninstall_dataset(
    dataset_id: str, formats: list[str] | None = None, keep_files: bool = False
):
    """Uninstall PLATEAU datasets."""
    config = Config()
    if dataset_id not in config.datasets:
        raise RuntimeError(f"Dataset '{dataset_id}' not found")

    entry = config.datasets[dataset_id]
    formats = formats or list(_get_data_items(entry))
    if not keep_files:
        for path in _filepaths(entry, formats):
            try:
                os.remove(path)
            except (OSError, ValueError, TypeError) as e:
                print(e, file=sys.stderr)

    for format in formats:
        entry.pop(format, None)
        if format == "citygml":
            entry.pop("_resource_id", None)
        entry.get("_prebuild", {}).pop(format, None)
    if not entry.get("_prebuild"):
        entry.pop("_prebuild", None)
    if not _get_data_items(entry):
        del config.datasets[dataset_id]
    config.save()
