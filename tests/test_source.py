from pathlib import Path
from zipfile import ZipFile

import pytest

from plateaukit.readers.citygml.reader import CityGMLReader
from plateaukit.readers.citygml.source import DatasetSource
from plateaukit.transformers.filter_lod import LODFilteringTransformer


def test_local_and_archive(tmp_path):
    archive = next(Path(__file__).with_name("fixtures").glob("*5_op.zip"))
    source = DatasetSource.from_path(archive, ["bldg"], "sample")
    with ZipFile(archive) as z:
        for name in (*source.codelists, source.files[0]):
            z.extract(name.lstrip("/"), tmp_path)
    local = DatasetSource.from_path(tmp_path, ["bldg"], "sample")
    assert local == DatasetSource.direct(local.files)
    reader = CityGMLReader()
    direct = reader.scan_files(local.files)
    zipped = reader.scan_files(source.files[:1], zipfile=archive)
    assert (
        direct.read().city_objects[0].attributes
        == zipped.read().city_objects[0].attributes
    )
    LODFilteringTransformer(mode="highest").transform(direct)
    assert not zipped.transformers
    assert len(direct.split(1)[0].read().city_objects[0].geometry) == 1


def test_nested_udx(tmp_path):
    archive = tmp_path / "nested.zip"
    with ZipFile(archive, "w") as z:
        z.writestr("prefix/udx/fld/river/1.gml", "")
    assert DatasetSource.from_path(archive, ["fld"], "sample").files == (
        "/prefix/udx/fld/river/1.gml",
    )
    with pytest.raises(RuntimeError, match="bldg"):
        DatasetSource.from_path(archive, ["bldg"], "sample")


def test_info_without_explicit_directory_entries(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from plateaukit.readers.citygml import CityGMLDataset

    archive = tmp_path / "subset.zip"
    with ZipFile(archive, "w") as z:
        z.writestr("subset/udx/fld/river/a.gml", "")
        z.writestr("subset/udx/bldg/b.gml", "")
    monkeypatch.setattr(
        "plateaukit.readers.citygml.citygml_dataset.Config",
        lambda: SimpleNamespace(datasets={"subset": {"citygml": str(archive)}}),
    )
    dataset = CityGMLDataset("subset")
    assert dataset.udx_dirs() == {"fld": "/subset/udx/fld", "bldg": "/subset/udx/bldg"}
    assert dataset._list_udx_files("fld") == ["/subset/udx/fld/river/a.gml"]
