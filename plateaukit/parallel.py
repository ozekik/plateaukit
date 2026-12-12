"""Process execution with parent-side progress and exception propagation."""
from concurrent.futures import ProcessPoolExecutor, as_completed

from rich.progress import Progress


def run_batches(write, jobs, description, **kwargs):
    with Progress() as progress, ProcessPoolExecutor() as pool:
        task = progress.add_task(description, total=len(jobs))
        pending = [pool.submit(write, batch, path, **kwargs) for batch, path in jobs]
        try:
            for future in as_completed(pending):
                future.result()
                progress.advance(task)
        finally:
            for future in pending:
                future.cancel()
