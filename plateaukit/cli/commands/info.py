from __future__ import annotations

from pathlib import Path

import click
from rich.console import Console

from plateaukit.config import Config, _get_data_items


@click.command("info")
@click.argument("dataset_id", nargs=1, required=True)
def info_cmd(dataset_id):
    """Show PLATEAU dataset information.

    PLATEAU データセットの情報を表示します。
    """
    from plateaukit.download.catalog import catalog_status, find_dataset
    from plateaukit.prebuild._provenance import prebuild_status
    from plateaukit.readers.citygml import CityGMLDataset, constants

    config = Config()

    remote_info = find_dataset(dataset_id)

    record = config.datasets.get(dataset_id)
    if not remote_info and not record:
        raise click.UsageError(f"Unknown dataset: {dataset_id}")

    console = Console(highlight=False)

    console.print(f"[b]{dataset_id}[/b]")
    if remote_info:
        console.print(f"[u]{remote_info['homepage']}")
        console.print(f"[b]Name:[/b] {remote_info['city_name']}")
        console.print(f"[b]Version:[/b] {remote_info['version']}")

    if not record:
        console.print("[b]Installed Files:[/b]\n  (None)")
        return

    # COMPAT: Default to v2
    spec_version = record.get("_spec", "2")
    if spec_version in {"1", "2"}:
        data_type_display_names = constants.data_type_display_names_v2
    elif spec_version == "3":
        data_type_display_names = constants.data_type_display_names_v3
    elif spec_version in {"4", "5"}:
        data_type_display_names = constants.data_type_display_names_v4
    else:
        raise RuntimeError(f"Unknown spec version: {spec_version}")

    console.print(f"[b]PLATEAU CityGML Spec:[/b] v{spec_version}")

    status = catalog_status(dataset_id, record)
    console.print(f"[b]Catalog:[/b] {status['catalog']}")
    if status["changes"]:
        console.print(f"  Latest: {status['latest']} ({', '.join(status['changes'])})")
    for product, state in prebuild_status(record).items():
        console.print(f"[b]Prebuild {product}:[/b] {state}")

    console.print("[b]Installed Files:[/b]")
    for format, path in _get_data_items(record).items():
        console.print(f"  {format}: {path}")

    if not record.get("citygml") or not Path(record["citygml"]).exists():
        console.print("CityGML source unavailable")
        return

    dataset = CityGMLDataset(dataset_id)
    udx_dirs = dataset.udx_dirs()

    console.print("[b]Data Types:[/b]")
    for udx_type, path in udx_dirs.items():
        type_name = data_type_display_names.get(udx_type, {}).get("ja", udx_type)
        console.print(f"  {type_name} ({udx_type}): {path}")

    console.print("[b]Attributes:[/b]")

    with console.status(
        "[bold]Processing...", spinner="simpleDotsScrolling"
    ) as _status:
        for udx_type in udx_dirs:
            type_name = data_type_display_names.get(udx_type, {}).get("ja", udx_type)
            console.print(f"  [b]{type_name} ({udx_type}):[/b]")
            for attr in dataset.scan_attributes(udx_type):
                console.print(f"    {attr.get('name')} ({attr['tag']})")
