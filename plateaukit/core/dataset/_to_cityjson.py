from os import PathLike
from typing import Literal

from plateaukit.core.export import ExportOptions, dataset_source, export


def to_cityjson(
    self,
    outfile: str | PathLike,
    *,
    types: list[str] = ["bldg"],
    object_types=None,
    lod_mode: Literal["highest", "all", "values"] = "highest",
    lod_values: list[str] | None = None,
    ground: bool = False,
    seq: bool = False,
    split: int = 1,
    selection: list[str] | None = None,
    target_epsg: int | None = None,
    progress_messages: dict | None = None,
    strict: bool = False,
    **kwargs,
):
    """Export CityJSON from PLATEAU datasets.

    Args:
        outfile: Output file path.
        types: CityGML feature types.
        split: Split the output into specified number of files.
        seq: Export CityJSONSeq.
        **kwargs: Keyword arguments for the generator.
    """
    export(
        dataset_source(self.dataset_id, types),
        outfile,
        ExportOptions(
            seq,
            split,
            target_epsg,
            selection,
            progress_messages,
            object_types=object_types,
            ground=ground,
            strict=strict,
        ),
        cityjson=True,
        lod_mode=lod_mode,
        lod_values=lod_values,
    )
