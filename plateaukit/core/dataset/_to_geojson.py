from os import PathLike

from plateaukit.core.export import ExportOptions, dataset_source, export


def to_geojson(
    self,
    outfile: str | PathLike,
    *,
    altitude: bool = True,
    types: list[str] = ["bldg"],
    # group_by_type: bool = True,
    object_types=None,
    include_object_type: bool = True,
    ground: bool = False,
    seq=False,
    split: int = 1,
    selection: list[str] | None = None,
    target_epsg: int | None = None,
    progress_messages: dict | None = None,
    strict: bool = False,
    **kwargs,
):
    """Export GeoJSON from PLATEAU datasets.

    Args:
        outfile: Output file path.
        types: CityGML object types to include.
        split: Split the output into specified number of files.
        seq: Export GeoJSONSeq.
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
        altitude=altitude,
        include_object_type=include_object_type,
    )


def dem_to_geojson(
    self,
    outfile: str | PathLike,
    *,
    seq=False,
    split: int = 1,
    selection: list[str] | None = None,
    target_epsg: int | None = None,
    target_reduction: float | None = None,
    progress_messages: dict | None = None,
    strict: bool = False,
    **kwargs,
):
    """Export GeoJSON from PLATEAU dataset DEMs.

    Args:
        outfile: Output file path.
        types: CityGML object types to include.
        split: Split the output into specified number of files.
        seq: Export GeoJSONSeq.
        **kwargs: Keyword arguments for the generator.
    """
    if target_reduction is not None:
        raise NotImplementedError(
            "DEM simplification with target_reduction is not supported"
        )
    export(
        dataset_source(self.dataset_id, ["dem"]),
        outfile,
        ExportOptions(
            seq, split, target_epsg, selection, progress_messages, strict=strict
        ),
        altitude=True,
    )
