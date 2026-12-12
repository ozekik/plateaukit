"""Resolve CityGML resources before dispatching work to readers."""

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, is_zipfile

import fsspec


@dataclass(frozen=True)
class DatasetSource:
    files: tuple[str, ...]
    codelists: tuple[str, ...]
    archive: Path | None = None

    @classmethod
    def from_path(cls, path, types, dataset_id):
        path = Path(path)
        if not types:
            raise Exception("Missing object types")
        if is_zipfile(path):
            with ZipFile(path) as z:
                names = z.namelist()
            files = []
            for kind in types:
                matches = [
                    "/" + n.lstrip("/")
                    for n in names
                    if f"/udx/{kind}/" in "/" + n and n.endswith(".gml")
                ]
                if not matches:
                    raise RuntimeError(
                        f"Data type '{kind}' not found in '{dataset_id}'"
                    )
                files.extend(matches)
            return cls(tuple(sorted(files)), archive_codelists(names), path)
        files = sorted(
            str(p) for kind in types for p in (path / "udx" / kind).rglob("*.gml")
        )
        return cls(tuple(files), local_codelists(path))

    @classmethod
    def direct(cls, files):
        roots = {
            p.parent
            for name in files
            for p in Path(name).resolve().parents
            if p.name == "udx"
        }
        return cls(
            tuple(files),
            tuple(n for root in sorted(roots) for n in local_codelists(root)),
        )


def archive_codelists(names):
    return tuple(
        str(PurePosixPath("/", n))
        for n in names
        if "/codelists/" in "/" + n and n.endswith(".xml")
    )


def local_codelists(root):
    return tuple(sorted(str(p) for p in (root / "codelists").rglob("*.xml")))


def filesystem(archive):
    if archive is None:
        return fsspec.filesystem("file")
    return fsspec.filesystem("zip", fo=str(archive), skip_instance_cache=True)
