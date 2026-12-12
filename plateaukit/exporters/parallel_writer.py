from pathlib import Path
from tempfile import TemporaryDirectory

from plateaukit.logger import logger
from plateaukit.parallel import run_batches


def _write(batch, path, *, writer, **kwargs):
    writer.write_to(batch, path, **kwargs)
    return batch.reader.report


class ParallelWriter:
    def __init__(self, writer_cls):
        self.writer = writer_cls()

    def transform(
        self, readable, outfile: str, *, split=2, progress_messages=None, **kwargs
    ):
        path = Path(outfile)
        description = (progress_messages or {}).get("description", "Processing...")
        batches = readable.split(split)
        # Publish only after every worker succeeds.
        with TemporaryDirectory(dir=path.parent) as tmp:
            jobs = [
                (
                    batch,
                    Path(tmp)
                    / (f"{path.stem}.{i}{path.suffix}" if split > 1 else path.name),
                )
                for i, batch in enumerate(batches, 1)
            ]
            reports = run_batches(
                _write, jobs, description, writer=self.writer, **kwargs
            )
            for _, staged in jobs:
                staged.replace(path.parent / staged.name)
        logger.info(
            "Read {} | Written {} | Skipped {} | Failed {}",
            sum(r.read for r in reports),
            sum(r.written for r in reports),
            sum(r.skipped for r in reports),
            sum(r.failed for r in reports),
        )
