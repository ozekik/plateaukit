"""Shared CityGML export use case for the Python API and CLI."""

from dataclasses import dataclass

from plateaukit.config import Config
from plateaukit.exporters.cityjson.writer import CityJSONWriter
from plateaukit.exporters.geojson.writer import GeoJSONWriter
from plateaukit.exporters.parallel_writer import ParallelWriter
from plateaukit.readers.citygml.reader import CityGMLReader
from plateaukit.readers.citygml.source import DatasetSource
from plateaukit.transformers.filter_lod import LODFilteringTransformer
from plateaukit.transformers.reprojection import ReprojectionTransformer


def dataset_source(dataset_id, types):
    if not dataset_id:
        raise Exception("Missing dataset_id")
    record = Config().datasets[dataset_id]
    if "citygml" not in record:
        raise Exception("Missing CityGML data")
    return DatasetSource.from_path(record["citygml"], types, dataset_id)


@dataclass(frozen=True)
class ExportOptions:
    seq: bool = False
    split: int = 1
    target_epsg: int | None = None
    selection: list[str] | None = None
    progress_messages: dict | None = None


def export(
    source,
    outfile,
    options,
    *,
    cityjson=False,
    lod_mode="highest",
    lod_values=None,
    altitude=False,
    include_object_type=True,
):
    stream = CityGMLReader().scan_files(
        source.files,
        codelist_infiles=source.codelists,
        zipfile=source.archive,
        selection=options.selection,
    )
    if cityjson:
        stream = LODFilteringTransformer(mode=lod_mode, values=lod_values).transform(
            stream
        )
        writer = CityJSONWriter
        params = {}
    else:
        writer = GeoJSONWriter
        params = dict(altitude=altitude, include_object_type=include_object_type)
    if options.target_epsg:
        stream = ReprojectionTransformer(target_epsg=options.target_epsg).transform(
            stream
        )
    ParallelWriter(writer).transform(
        stream,
        str(outfile),
        seq=options.seq,
        split=options.split,
        progress_messages=options.progress_messages,
        **params,
    )
