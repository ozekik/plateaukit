from __future__ import annotations

import click

from plateaukit.cli.base import cli
from plateaukit.constants import EXPORT_TYPES
from plateaukit.core.dataset import load_dataset
from plateaukit.core.export import ExportOptions, export
from plateaukit.logger import set_log_level
from plateaukit.readers.citygml.source import DatasetSource


@cli.command(name="export-cityjson", aliases=["generate-cityjson"])
@click.argument("infiles", nargs=-1)
@click.argument("outfile", nargs=1, required=True)
@click.option("--dataset", "dataset_id", help='Dataset ID (e.g. "plateau-tokyo23ku")')
@click.option(
    "--type",
    "-t",
    "types",
    type=click.Choice(EXPORT_TYPES),
    default=["bldg"],
    multiple=True,
)
@click.option(
    "--split", default=1, help="Split the output into specified number of files"
)
@click.option(
    "--ground", is_flag=True, default=False, help="Shift objects to the ground level"
)
@click.option(
    "--lod-mode",
    "lod_mode",
    type=click.Choice(["highest", "all"], case_sensitive=True),
    default="highest",
    help="LOD filtering mode: 'highest' (default), 'all'",
)
@click.option("--seq", is_flag=True, default=False, help="Export CityJSONSeq")
@click.option(
    "--target-epsg",
    type=int,
    default=None,
    help="EPSG code for the output CityJSON file",
)
# # @click.option(
# #     "--precision",
# #     help="Number of decimal places to keep for geometry vertices (default: 16).",
# )
@click.option(
    "--strict", is_flag=True, help="Fail on the first unreadable city object."
)
def export_cityjson_cmd(
    strict,
    infiles,
    outfile,
    dataset_id,
    types,
    split,
    ground,
    lod_mode,
    seq,
    target_epsg,
):
    """Export CityJSON from PLATEAU datasets.

    PLATEAU データセットから CityJSON を出力します。
    """

    if not infiles and not dataset_id:
        raise click.UsageError("Missing argument/option: infiles or --dataset")

    if infiles and dataset_id:
        raise click.UsageError("Too many argument")

    if dataset_id:
        dataset = load_dataset(dataset_id)
        dataset.to_cityjson(
            outfile,
            types=types,
            split=split,
            seq=seq,
            lod_mode=lod_mode,
            ground=ground,
            strict=strict,
            target_epsg=target_epsg,
        )

    else:
        export(
            DatasetSource.direct(infiles),
            outfile,
            ExportOptions(seq, split, target_epsg, ground=ground, strict=strict),
            cityjson=True,
            lod_mode=lod_mode,
        )


@cli.command(name="export-geojson", aliases=["generate-geojson"])
@click.argument("infiles", nargs=-1)
@click.argument("outfile", nargs=1, required=True)
@click.option("--dataset", "dataset_id", help='Dataset ID (e.g. "plateau-tokyo23ku")')
@click.option(
    "--type",
    "-t",
    "types",
    type=click.Choice(EXPORT_TYPES),
    default=["bldg"],
    multiple=True,
)
@click.option("--seq", is_flag=True, default=False, help="Export GeoJSONSeq")
@click.option("--split", default=1)
@click.option("--altitude", is_flag=True, default=True, help="Include altitude")
@click.option(
    "--target-epsg",
    type=int,
    default=None,
    help="EPSG code for the output GeoJSON file",
)
@click.option("-v", "verbose", count=True, default=0, help="Verbose")
@click.option(
    "--ground", is_flag=True, help="Shift each object's lowest elevation to zero"
)
@click.option(
    "--strict", is_flag=True, help="Fail on the first unreadable city object."
)
def export_geojson_cmd(
    strict,
    ground,
    infiles,
    outfile,
    dataset_id: str,
    types: list[str],
    seq: bool,
    split: int,
    altitude: bool,
    target_epsg: int,
    verbose: int,
):
    """Export GeoJSON from PLATEAU datasets.

    PLATEAU データセットから GeoJSON を出力します。
    """

    if verbose >= 2:
        set_log_level("DEBUG")

    # _export_geojson(infiles, outfile, dataset_id, types=types, seq=seq, split=split)

    if not infiles and not dataset_id:
        raise click.UsageError("Missing argument: infiles or dataset")

    if infiles and dataset_id:
        raise click.UsageError("Too many arguments")

    if dataset_id:
        dataset = load_dataset(dataset_id)
        dataset.to_geojson(
            outfile,
            altitude=altitude,
            ground=ground,
            strict=strict,
            target_epsg=target_epsg,
            types=types,
            seq=seq,
            split=split,
        )
    else:
        export(
            DatasetSource.direct(infiles),
            outfile,
            ExportOptions(seq, split, target_epsg, ground=ground, strict=strict),
            altitude=altitude,
        )


@click.command("export-qmesh")
@click.argument("infiles", nargs=-1)
@click.argument("outfile", nargs=1, required=True)
def export_qmesh_cmd(infiles, outfile):
    """Export Quantized Mesh from PLATEAU datasets. (Requires `pip install 'plateaukit[quantized_mesh]'`)

    PLATEAU データセットから Quantized Mesh を出力します。(要 `pip install 'plateaukit[quantized_mesh]'`)
    """
    raise NotImplementedError()
