"""Measure import, prebuild and repeated spatial queries on a local CityGML ZIP.

Run with python -m tools.benchmark_storage ARCHIVE [--split N] [--queries N].
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch


def _import_time():
    statement = (
        "from time import perf_counter; start = perf_counter(); "
        "import plateaukit; print(perf_counter() - start)"
    )
    return median(
        float(subprocess.check_output([sys.executable, "-c", statement]))
        for _ in range(5)
    )


def _queries(dataset, count):
    start = perf_counter()
    frame = dataset.load_gdf()["bldg"]
    load_s = perf_counter() - start
    xmin, ymin, xmax, ymax = frame.total_bounds
    dx, dy = (xmax - xmin) / 10, (ymax - ymin) / 10
    bounds = [
        [xmin + i * dx, ymin + j * dy, xmin + (i + 1) * dx, ymin + (j + 1) * dy]
        for i in range(10)
        for j in range(10)
    ]
    start = perf_counter()
    first = dataset.area_from_bbox(bounds[0])
    first_s = perf_counter() - start
    start = perf_counter()
    hits = sum(
        len(dataset.area_from_bbox(bounds[n % len(bounds)]).gdf) for n in range(count)
    )
    return {
        "load_s": load_s,
        "buildings": len(frame),
        "first_query_s": first_s,
        "first_hits": len(first.gdf),
        "queries": count,
        "query_s": perf_counter() - start,
        "hits": hits,
    }


def benchmark(archive: Path, split: int, queries: int):
    report = {"import_s": _import_time(), "split": split}
    from plateaukit import Dataset
    from plateaukit.config import Config
    from plateaukit.prebuild import prebuild

    with (
        TemporaryDirectory() as path,
        patch("plateaukit.config.user_config_dir", return_value=path),
        patch.object(Config.__private_attributes__["_data_dir"], "default", path),
    ):
        config = Config()
        config.datasets["bench"] = {"citygml": str(archive.resolve(strict=True))}
        config.save()
        start = perf_counter()
        prebuild("bench", split=split)
        report["prebuild_s"] = perf_counter() - start
        report.update(_queries(Dataset("bench"), queries))

    try:
        import resource
    except ImportError:
        pass
    else:
        report["parent_peak_mib"] = resource.getrusage(
            resource.RUSAGE_SELF
        ).ru_maxrss / (1024**2 if sys.platform == "darwin" else 1024)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--split", type=int, default=1)
    parser.add_argument("--queries", type=int, default=1000)
    args = parser.parse_args()
    print(json.dumps(benchmark(args.archive, args.split, args.queries)))
