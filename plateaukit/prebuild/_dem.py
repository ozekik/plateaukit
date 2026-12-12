from pathlib import Path

from plateaukit.core.dataset import load_dataset

from ._storage import write_layer


def _prebuild_dem(
    dataset_id: str,
    outfile: str = "/tmp/dem.parquet",
    tmpdir: str = "/tmp",
    split: int = 10,
):
    dataset = load_dataset(dataset_id)

    outfile_geojsonl = Path(tmpdir, f"{dataset_id}.dem.geojsonl")
    dataset.dem_to_geojson(
        outfile_geojsonl,
        seq=True,
        split=split,
        target_reduction=0.9,
        progress_messages={"description": "Generating GeoJSONSeq files: dem"},
    )

    write_layer(Path(tmpdir), "dem", Path(outfile))
