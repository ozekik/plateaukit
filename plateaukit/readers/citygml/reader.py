import io
import math
import os.path
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from zipfile import ZipFile

from plateaukit import utils
from plateaukit.readers.citygml import PLATEAUCityGMLParser

from .ir_models import IRDocument, IRMetadata
from .report import ConversionReport
from .source import DatasetSource, archive_codelists, filesystem


class Readable:
    def __init__(self, files, *args, reader_cls, transformers=None, **kwargs):
        self.reader_cls = reader_cls
        self.reader = reader_cls()
        self.files = files
        self.transformers = list(transformers or ())
        self.args = args
        self.kwargs = kwargs

    def read(self):
        document = self.reader.read_files(self.files, *self.args, **self.kwargs)

        for transformer in self.transformers:
            document = transformer.transform_document(document)

        return document

    def iter_documents(self, batch_size=256):
        """Read and transform a bounded batch, including metadata for empty inputs."""
        objects = self.reader.iter_objects(self.files, *self.args, **self.kwargs)
        first = True
        while True:
            batch = list(islice(objects, batch_size))
            if not batch and not first:
                break
            document = IRDocument(
                IRMetadata(self.kwargs.get("target_epsg", 4326)), batch
            )
            for transformer in self.transformers:
                document = transformer.transform_document(document)
            yield document
            first = False
            if len(batch) < batch_size:
                break

    def split(self, split_n):
        if split_n < 1:
            raise ValueError("split must be positive")
        if not self.files:
            raise ValueError("No input files")
        group_size = math.ceil(len(self.files) / split_n)

        return [
            Readable(
                files,
                *self.args,
                reader_cls=self.reader_cls,
                transformers=self.transformers,
                **self.kwargs,
            )
            for files in utils.chunker(self.files, group_size)
        ]

    def __len__(self):
        return len(self.files)


@dataclass
class ConcurrentStatus:
    quit = None


class CityGMLReader:
    def __init__(self, concurrent_status=None):
        self.report = ConversionReport()
        self.concurrent_status = concurrent_status or ConcurrentStatus()

    def _make_codelist_file_map(self, codelist_infiles, base_path, *, zip_fs=None):
        _open = zip_fs.open

        codelist_file_map = dict()

        for codelist_infile in codelist_infiles:
            with _open(codelist_infile, "rb") as f:
                relative_path = os.path.relpath(codelist_infile, base_path)
                codelist_file_map[relative_path] = io.BytesIO(f.read())

        return codelist_file_map

    def scan_files(
        self,
        infiles,
        *,
        codelist_infiles=None,
        zipfile=None,
        selection: list[str] | None = None,
        strict: bool = False,
    ):
        """Return a Readable object for the given files."""

        if codelist_infiles is None:
            if zipfile:
                with ZipFile(zipfile) as archive:
                    codelist_infiles = archive_codelists(archive.namelist())
            else:
                codelist_infiles = DatasetSource.direct(infiles).codelists

        return Readable(
            infiles,
            reader_cls=CityGMLReader,
            codelist_infiles=codelist_infiles,
            zipfile=zipfile,
            selection=selection,
            strict=strict,
        )

    def read_files(
        self,
        infiles,
        *,
        codelist_infiles=None,
        zipfile=None,
        target_epsg=4326,  # NOTE: Default to WGS84
        selection: list[str] | None = None,
        strict: bool = False,
    ):
        objects = self.iter_objects(
            infiles,
            codelist_infiles=codelist_infiles,
            zipfile=zipfile,
            target_epsg=target_epsg,
            selection=selection,
            strict=strict,
        )
        return IRDocument(IRMetadata(target_epsg), list(objects))

    def iter_objects(
        self,
        infiles,
        *,
        codelist_infiles=None,
        zipfile=None,
        target_epsg=4326,  # NOTE: Default to WGS84
        selection: list[str] | None = None,
        strict: bool = False,
    ):
        if codelist_infiles is None:
            if zipfile:
                with ZipFile(zipfile) as archive:
                    codelist_infiles = archive_codelists(archive.namelist())
            else:
                codelist_infiles = DatasetSource.direct(infiles).codelists

        zip_fs = filesystem(zipfile)
        try:
            codelist_file_map = {}
            if infiles:
                base_path = Path(infiles[0]).parent  # TODO: Fix this
                codelist_file_map = self._make_codelist_file_map(
                    codelist_infiles, base_path, zip_fs=zip_fs
                )

            parser = PLATEAUCityGMLParser(
                target_epsg=target_epsg, codelist_file_map=codelist_file_map
            )

            parser.strict = strict
            parser.report = self.report
            _open = zip_fs.open

            for infile in infiles:
                with _open(infile, "rb") as f:
                    co_iter = parser.iterparse(f, selection=selection)

                    for city_obj in co_iter:
                        if (
                            self.concurrent_status.quit
                            and self.concurrent_status.quit.is_set()
                        ):
                            raise SystemExit

                        yield city_obj
        finally:
            if zipfile:
                zip_fs.close()
