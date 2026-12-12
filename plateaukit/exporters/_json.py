"""Write JSON sequences without collecting an entire dataset in memory."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory


def write_json(source, outfile, transform, seq, *, header=False, **options):
    if not seq:
        document = source.read() if hasattr(source, "read") else source
        value = transform(document, seq=False, **options)
        Path(outfile).write_text(
            json.dumps(value, separators=(",", ":"), ensure_ascii=False),
            encoding="utf-8",
        )
        return

    if hasattr(source, "iter_documents"):
        documents = source.iter_documents()
    else:
        documents = (source.read() if hasattr(source, "read") else source,)

    path = Path(outfile)
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "sequence"
        with staged.open("w", encoding="utf-8") as stream:
            for index, document in enumerate(documents):
                lines = iter(transform(document, seq=True, **options))
                if header and index:
                    next(lines)
                for line in lines:
                    stream.write(
                        json.dumps(line, separators=(",", ":"), ensure_ascii=False)
                        + "\n"
                    )
        staged.replace(path)
