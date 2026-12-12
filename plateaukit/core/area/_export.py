from contextlib import nullcontext
from typing import TextIO

from plateaukit.config import Config


def to_geojson(self, file: str | None = None):
    """Export the area in GeoJSON format."""

    # TODO: Support GeoJSONSeq

    data = self.gdf.to_json(ensure_ascii=False)

    if file is not None:
        with open(file, "w", encoding="utf-8") as f:
            f.write(data)
    else:
        return data


def to_cityjson(
    self,
    file: str | TextIO,
    *,
    types: list[str] | None = None,
    ground: bool = False,
    seq: bool = False,
    target_epsg: int = 4326,
):
    """Export the area in CityJSON format."""

    # TODO: Support IOBase as file

    from plateaukit import Dataset

    if self._datasets is None:
        raise RuntimeError("Missing dataset information")

    types = list(self.layers.keys()) if types is None else types

    selection = [
        object_id for layer in self.layers.values() for object_id in layer.gdf["gmlId"]
    ]
    config = Config()
    for dataset_id in self._datasets:
        path = config.datasets.get(dataset_id, {}).get("cityobjects")
        if seq and path and target_epsg == 4326:
            from pyarrow import dataset as ds

            # Project and filter at the Parquet reader, before materializing
            # large CityJSON payloads. Older pandas Parquet files work too.
            source = ds.dataset(path, format="parquet")
            output = (
                open(file, "w", encoding="utf-8")
                if isinstance(file, str)
                else nullcontext(file)
            )
            with output as stream:
                stream.write(
                    '{"type":"CityJSON","version":"2.0","transform":{"scale":[1.0,1.0,1.0],"translate":[0.0,0.0,0.0]},'
                    + f'"metadata":{{"referenceSystem":"https://www.opengis.net/def/crs/EPSG/0/{target_epsg}"}},"vertices":[]}}\n'
                )
                if selection:
                    for batch in source.to_batches(
                        columns=["cityjson"],
                        filter=ds.field("_id").isin(selection),
                        batch_size=1024,
                    ):
                        stream.writelines(
                            line.as_py() + "\n" for line in batch.column(0)
                        )
                if not isinstance(file, str):
                    stream.seek(0)
        else:
            if not isinstance(file, str):
                raise ValueError("File-like object is not supported for direct export")

            dataset = Dataset(dataset_id)

            dataset.to_cityjson(
                file,
                types=types,
                ground=ground,
                selection=selection,
                target_epsg=target_epsg,
                seq=seq,
            )
