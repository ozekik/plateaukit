"""Run with python -m tools.benchmark_export ARCHIVE [--limit N]."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile

from plateaukit.exporters.cityjson.writer import CityJSONWriter
from plateaukit.exporters.geojson2.writer import GeoJSONWriter
from plateaukit.readers.citygml.reader import CityGMLReader


def benchmark(archive, limit=None):
    with ZipFile(archive) as z:
        names = sorted(
            "/" + n for n in z.namelist() if "udx/bldg/" in n and n.endswith(".gml")
        )[:limit]
    if not names:
        raise ValueError("No building files")
    start = perf_counter()
    stream = CityGMLReader().scan_files(names, zipfile=archive)
    document = stream.read()
    report = dict(
        files=len(names),
        objects=len(document.city_objects),
        read_s=perf_counter() - start,
    )
    with TemporaryDirectory() as folder:
        for writer in (GeoJSONWriter(), CityJSONWriter()):
            path = Path(folder) / "output.json"
            start = perf_counter()
            writer.write_to(document, str(path))
            report[type(writer).__name__] = dict(
                seconds=perf_counter() - start, bytes=path.stat().st_size
            )
    try:
        import resource
        import sys

        report["peak_mib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (
            1024**2 if sys.platform == "darwin" else 1024
        )
    except ImportError:
        pass
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    print(json.dumps(benchmark(args.archive, args.limit)))
