import json
from itertools import islice
from pathlib import Path

from plateaukit.core.dataset import load_dataset


def _cityobjects(directory: Path, layers):
    for layer in layers:
        for path in directory.glob(f"*.{layer}.city.*jsonl"):
            with path.open(encoding="utf-8") as source:
                next(source, None)  # CityJSONSeq header
                for line in source:
                    cityjson = line.strip()
                    for object_id in json.loads(cityjson)["CityObjects"]:
                        yield object_id, cityjson


def _prebuild_cityobjects_db(
    dataset_id: str,
    outfile: str = "/tmp/cityobjects.parquet",
    types: list[str] = ["bldg", "tran", "brid"],
    tmpdir: str = "/tmp",
    split: int = 10,
):
    dataset = load_dataset(dataset_id)
    directory = Path(tmpdir)
    for layer in types:
        dataset.to_cityjson(
            directory / f"{dataset_id}.{layer}.city.jsonl",
            types=[layer],
            seq=True,
            split=split,
            progress_messages={"description": f"Generating CityJSONSeq files: {layer}"},
        )

    _write_cityobjects(_cityobjects(directory, types), outfile)


def _write_cityobjects(records, outfile):
    """Limit memory to one row group, even for multi-file datasets."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    schema = pa.schema([("_id", pa.string()), ("cityjson", pa.string())])
    records = iter(records)
    with pq.ParquetWriter(outfile, schema, compression="zstd") as writer:
        while rows := list(islice(records, 1024)):
            writer.write_table(pa.Table.from_arrays(list(zip(*rows)), schema=schema))
