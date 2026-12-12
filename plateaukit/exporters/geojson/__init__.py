from glob import glob
from os import PathLike
from pathlib import Path
from .writer import GeoJSONWriter

__all__ = ["geojson_from_citygml", "GeoJSONWriter"]


def geojson_from_citygml(
    infiles: list[str | PathLike],
    outfile: str | PathLike,
    *,
    types: list[str],
    altitude: bool = True,
    seq: bool = False,
    split: int,
    include_type: bool = False,
    zipfile: str | PathLike | None = None,
    codelist_infiles=None,
    **kwargs,
):
    """Generate GeoJSON file(s) from CityGML files."""

    from plateaukit.core.export import ExportOptions, export
    from plateaukit.readers.citygml.source import DatasetSource, archive_codelists
    from zipfile import ZipFile

    if zipfile:
        with ZipFile(zipfile) as archive:
            codes = codelist_infiles or archive_codelists(archive.namelist())
        source = DatasetSource(tuple(sorted(infiles)), tuple(codes), Path(zipfile))
    else:
        files = sorted(name for pattern in infiles for name in glob(str(pattern)))
        source = DatasetSource.direct(files)
        if codelist_infiles:
            source = DatasetSource(source.files, tuple(codelist_infiles))
    for kind in types:
        if kind not in {"bldg", "brid", "tran"}:
            raise NotImplementedError(kind)
        path = Path(outfile)
        if len(types) > 1:
            path = path.with_stem(f"{path.stem}.{kind}")
        selected = tuple(
            f for f in source.files if f"/udx/{kind}/" in "/" + Path(f).as_posix()
        )
        subset = DatasetSource(
            selected or source.files, source.codelists, source.archive
        )
        export(
            subset,
            path,
            ExportOptions(seq, split, progress_messages=kwargs.get("progress")),
            altitude=altitude,
            include_object_type=include_type,
        )
