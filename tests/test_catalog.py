from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from plateaukit import installer
from plateaukit.download import city_list, downloader
from plateaukit.download.catalog import build_city_list, require_dataset
from plateaukit.download.list import base_city_list

TAIJI = "plateau-30422-taiji-cho-2021"


@pytest.fixture
def registry(tmp_path, monkeypatch):
    config = SimpleNamespace(data_dir=tmp_path, datasets={}, save=Mock())
    monkeypatch.setattr(installer, "Config", lambda: config)
    return config


def test_catalog_is_repeatable_and_unique():
    assert build_city_list(base_city_list) == city_list
    assert len(city_list) == len({row["dataset_id"] for row in city_list})
    for spec in "234":
        assert require_dataset(f"{TAIJI}.v{spec}")["spec"] == spec
    assert require_dataset(TAIJI)["spec"] == "4"


def test_local_install_and_legacy_parquet(registry):
    path = registry.data_dir / "local.zip"
    path.touch()
    installer.install_dataset(TAIJI, local=path)
    assert installer.list_installed_datasets() == [TAIJI]
    assert installer.is_dataset_installed(TAIJI, "citygml")
    entry = registry.datasets[TAIJI]
    assert entry == {"_spec": "4", "citygml": str(path.resolve())}
    with pytest.raises(RuntimeError, match="already installed"):
        installer.install_dataset(TAIJI, local=path)
    for record in ("a", {"bldg": "a"}):
        entry["parquet"] = record
        assert installer.get_dataset_filepaths(TAIJI, ["parquet"]) == ["a"]
    installer.uninstall_dataset(TAIJI, ["parquet"], keep_files=True)
    assert installer.is_dataset_installed(TAIJI, "citygml")
    installer.uninstall_dataset(TAIJI, keep_files=True)
    assert path.exists() and not registry.datasets


def test_reject_mismatched_spec_without_mutation(registry):
    registry.datasets[TAIJI] = {"citygml": "old.zip"}
    with pytest.raises(RuntimeError, match="v2 is already installed"):
        installer.install_dataset(TAIJI, force=True)
    assert registry.datasets[TAIJI] == {"citygml": "old.zip"}
    registry.save.assert_not_called()


@pytest.mark.parametrize(
    "args,error",
    [
        ({"dataset_id": ""}, "Missing dataset_id"),
        ({"dataset_id": "invalid"}, "Invalid dataset name"),
        ({"dataset_id": TAIJI, "format": "unknown"}, "not available"),
        ({"dataset_id": TAIJI, "local": "nonexistent.zip"}, "Local file not found"),
    ],
)
def test_invalid_install(registry, args, error):
    with pytest.raises(RuntimeError, match=error):
        installer.install_dataset(**args)
    registry.save.assert_not_called()
    assert not registry.datasets


def test_remote_install(registry, monkeypatch):
    download = Mock(return_value="file.zip")
    monkeypatch.setattr(downloader, "download_resource", download)
    installer.install_dataset(TAIJI)
    download.assert_called_once_with(
        require_dataset(TAIJI)["citygml"], dest=registry.data_dir
    )
    assert registry.datasets[TAIJI]["citygml"] == "file.zip"
    registry.save.assert_called_once()


@pytest.mark.parametrize("length", [3, 10])
def test_atomic_download(tmp_path, monkeypatch, length):
    dest = tmp_path / "file.zip"
    dest.write_bytes(b"old")
    metadata = MagicMock()
    metadata.json.return_value = {
        "success": True,
        "result": {"url": "https://example.org/file.zip?query"},
    }
    response = MagicMock(headers={"Content-Length": str(length)}, raw=BytesIO(b"new"))
    for obj in metadata, response:
        obj.__enter__.return_value = obj
    monkeypatch.setattr(
        downloader.requests, "get", Mock(side_effect=[metadata, response])
    )
    if length == 3:
        assert downloader.download_resource("id", tmp_path) == str(dest)
        assert dest.read_bytes() == b"new"
    else:
        with pytest.raises(OSError, match="Incomplete"):
            downloader.download_resource("id", tmp_path)
        assert dest.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [dest]
