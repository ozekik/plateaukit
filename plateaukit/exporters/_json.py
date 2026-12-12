"""Atomic JSON output, streaming independent features in bounded batches."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory


def _documents(source):
    if hasattr(source, "iter_documents"):
        yield from source.iter_documents()
    else:
        yield source.read() if hasattr(source, "read") else source


def write_json(source, outfile, transform, seq, *, header=False, **options):
    path = Path(outfile)
    encode = json.JSONEncoder(separators=(",", ":"), ensure_ascii=False).encode
    count = 0
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "output"
        with staged.open("w", encoding="utf-8") as stream:
            if header and not seq:
                # Indexed CityJSON shares one vertex table across all features.
                document = source.read() if hasattr(source, "read") else source
                value = transform(document, seq=False, **options)
                count = len(value["CityObjects"])
                stream.write(encode(value))
            else:
                if not seq:
                    stream.write('{"type":"FeatureCollection","features":[')
                for index, document in enumerate(_documents(source)):
                    lines = iter(transform(document, seq=True, **options))
                    if header:
                        meta = next(lines)
                        if index == 0:
                            stream.write(encode(meta) + "\n")
                    for line in lines:
                        if not seq and count:
                            stream.write(",")
                        stream.write(encode(line))
                        if seq:
                            stream.write("\n")
                        count += 1
                if not seq:
                    stream.write("]}")
        staged.replace(path)
    if hasattr(source, "reader"):
        source.reader.report.written = count
