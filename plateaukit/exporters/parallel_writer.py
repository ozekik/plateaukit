from pathlib import Path

from plateaukit.parallel import run_batches


class ParallelWriter:
    def __init__(self, writer_cls):
        self.writer = writer_cls()

    def transform(
        self, readable, outfile: str, *, split=2, progress_messages=None, **kwargs
    ):
        path = Path(outfile)
        jobs = [
            (batch, path.with_stem(f"{path.stem}.{i}") if split > 1 else outfile)
            for i, batch in enumerate(readable.split(split), 1)
        ]
        description = (progress_messages or {}).get("description", "Processing...")
        run_batches(self.writer.write_to, jobs, description, **kwargs)
