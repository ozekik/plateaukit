import json
from pathlib import Path

import pandas as pd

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

    frame = pd.DataFrame(
        _cityobjects(directory, types), columns=["_id", "cityjson"], dtype=str
    )
    frame.to_parquet(outfile, compression="zstd")
