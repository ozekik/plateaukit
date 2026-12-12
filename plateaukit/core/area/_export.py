"""Export spatial subsets to local paths and notebook text streams."""

import json
from contextlib import contextmanager
from os import PathLike
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TextIO

from plateaukit.config import Config


@contextmanager
def _output(file):
    if isinstance(file, (str, PathLike)):
        target = Path(file)
        with TemporaryDirectory(dir=target.parent) as directory:
            staged = Path(directory) / "output"
            with staged.open("w", encoding="utf-8") as stream:
                yield stream
            staged.replace(target)
    else:
        yield file
        # CityView and notebook callers read from the same stream.
        if file.seekable():
            file.seek(0)


def to_geojson(self, file=None, *, seq=False):
    if seq:
        lines = (
            json.dumps(feature, ensure_ascii=False) + "\n"
            for feature in self.gdf.iterfeatures()
        )
        if file is None:
            return "".join(lines)
        with _output(file) as stream:
            stream.writelines(lines)
    else:
        data = self.gdf.to_json(ensure_ascii=False)
        if file is None:
            return data
        with _output(file) as stream:
            stream.write(data)


def _cached_lines(path, selection):
    from pyarrow import dataset as ds

    # Project and filter before materializing large CityJSON payloads.
    for batch in ds.dataset(path, format="parquet").to_batches(
        columns=["cityjson"], filter=ds.field("_id").isin(selection), batch_size=1024
    ):
        for value in batch.column(0):
            yield value.as_py() + "\n"


def _parts(dataset_ids, selection, types, seq, ground, target_epsg, strict):
    from plateaukit import Dataset

    if not selection:
        return
    config = Config()
    for dataset_id in dict.fromkeys(dataset_ids):
        path = config.datasets.get(dataset_id, {}).get("cityobjects")
        if seq and path and target_epsg == 4326 and not ground:
            yield from _cached_lines(path, selection)
            continue

        with TemporaryDirectory() as directory:
            output = Path(directory) / "part.json"
            Dataset(dataset_id).to_cityjson(
                output,
                types=types,
                ground=ground,
                selection=selection,
                target_epsg=target_epsg,
                seq=seq,
                strict=strict,
            )
            with output.open(encoding="utf-8") as stream:
                if seq:
                    next(stream, None)  # One shared header for every dataset.
                    yield from stream
                else:
                    yield json.load(stream)


def _offset(boundaries, offset):
    if isinstance(boundaries, list):
        return [_offset(part, offset) for part in boundaries]
    return boundaries + offset


def _merge(result, part):
    offset = len(result["vertices"])
    result["vertices"].extend(part["vertices"])
    for key, obj in part["CityObjects"].items():
        if key in result["CityObjects"]:
            raise ValueError(f"Duplicate CityObject ID across datasets: {key}")
        if offset:
            for geometry in obj.get("geometry", []):
                geometry["boundaries"] = _offset(geometry["boundaries"], offset)
        result["CityObjects"][key] = obj


def to_cityjson(
    self,
    file: str | PathLike | TextIO,
    *,
    types: list[str] | None = None,
    ground: bool = False,
    seq: bool = False,
    target_epsg: int = 4326,
    strict: bool = False,
):
    from plateaukit.exporters.cityjson.writer import CityJSONWriter
    from plateaukit.readers.citygml.ir_models import IRMetadata

    if self._datasets is None:
        raise RuntimeError("Missing dataset information")

    names = [name for name in self.layers if types is None or name in types]
    selection = [
        object_id
        for name in names
        if not self.layers[name].gdf.empty
        for object_id in self.layers[name].gdf["gmlId"].dropna()
    ]
    parts = _parts(self._datasets, selection, names, seq, ground, target_epsg, strict)
    result = CityJSONWriter()._get_meta(IRMetadata(epsg=target_epsg))
    with _output(file) as stream:
        if seq:
            stream.write(json.dumps(result, separators=(",", ":")) + "\n")
            stream.writelines(parts)
        else:
            result.update(extensions={}, CityObjects={})
            for part in parts:
                _merge(result, part)
            json.dump(result, stream, ensure_ascii=False, separators=(",", ":"))
