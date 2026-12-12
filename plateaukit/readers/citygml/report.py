"""Per-batch counts. The parent aggregates only completed batches."""

from dataclasses import dataclass


@dataclass
class ConversionReport:
    read: int = 0
    written: int = 0
    failed: int = 0

    @property
    def skipped(self):
        return self.read - self.written - self.failed
