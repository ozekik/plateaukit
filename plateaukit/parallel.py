"""Execute file batches and propagate worker exceptions to the caller."""

import os
from concurrent.futures import ProcessPoolExecutor, as_completed

from rich.progress import Progress


def run_batches(write, jobs, description, **kwargs):
    with Progress() as progress:
        task = progress.add_task(description, total=len(jobs))
        if len(jobs) == 1:
            result = write(*jobs[0], **kwargs)
            progress.advance(task)
            return [result]

        # Each process owns its XML tree, coordinate arrays and ZIP stream.
        workers = min(len(jobs), os.cpu_count() or 1, 4)
        with ProcessPoolExecutor(max_workers=workers) as pool:
            pending = [
                pool.submit(write, batch, path, **kwargs) for batch, path in jobs
            ]
            results = []
            try:
                for future in as_completed(pending):
                    results.append(future.result())
                    progress.advance(task)
                return results
            finally:
                for future in pending:
                    future.cancel()
