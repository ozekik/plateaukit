import hashlib
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock
from zipfile import ZIP_STORED, ZipFile

import pytest
from click.testing import CliRunner

from plateaukit import installer
from plateaukit.cli.cli import cli
from plateaukit.config import Config
from plateaukit.download import downloader
from plateaukit.download.catalog import catalog_status, require_dataset
from plateaukit.prebuild import prebuild
from plateaukit.prebuild._provenance import (
    prebuild_status,
    provenance,
    register_products,
)

TAIJI = "plateau-30422-taiji-cho-2021"


@pytest.fixture
def registry(tmp_path, monkeypatch):
    monkeypatch.setattr("plateaukit.config.user_config_dir", lambda name: str(tmp_path))
    monkeypatch.setattr(
        Config.__private_attributes__["_data_dir"], "default", str(tmp_path / "data")
    )
    return Config()


def test_status_legacy_and_catalog_diff(registry, tmp_path):
    path = tmp_path / "legacy.parquet"
    path.touch()
    registry.datasets[TAIJI] = {"parquet": str(path)}
    registry.save()
    status = installer.dataset_status(TAIJI)
    assert status["changes"] == ["spec"]
    assert status["prebuild"] == {"parquet": "unknown"}
    assert catalog_status("discontinued", {})["catalog"] == "unlisted"
    assert "year" in catalog_status("plateau-27100-osaka-shi-2020.v2", {})["changes"]
    result = CliRunner().invoke(cli, ["list", "--updates"])
    assert result.exit_code == 0 and TAIJI in result.output and "spec" in result.output
    result = CliRunner().invoke(cli, ["info", TAIJI])
    assert result.exit_code == 0 and "unknown" in result.output
    assert "outdated" in result.output


def test_resource_tracking(registry, tmp_path, monkeypatch):
    path = tmp_path / "registered.zip"
    path.touch()
    monkeypatch.setattr(downloader, "download_resource", lambda *a, **kw: str(path))
    installer.install_dataset(TAIJI)
    entry = Config().datasets[TAIJI]
    assert entry["_resource_id"] == require_dataset(TAIJI)["citygml"]
    assert installer.dataset_status(TAIJI)["catalog"] == "current"
    entry["_resource_id"] = "older-resource"
    assert catalog_status(TAIJI, entry)["changes"] == ["resource"]
    installer.install_dataset(TAIJI, local=path, force=True)
    assert installer.dataset_status(TAIJI)["catalog"] == "unverified"


def test_verify_download(tmp_path, monkeypatch):
    archive = tmp_path / "archive.zip"
    with ZipFile(archive, "w", compression=ZIP_STORED) as z:
        z.writestr("udx/bldg/one.gml", b"data")
    original = archive.read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    downloader._verify_download(archive, {"hash": digest, "size": len(original)})
    with pytest.raises(OSError, match="checksum"):
        downloader._verify_download(archive, {"hash": "0" * 64})

    response = MagicMock(raw=BytesIO(original.replace(b"data", b"oops")), headers={})
    response.__enter__.return_value = response
    monkeypatch.setattr(downloader.requests, "get", lambda *a, **kw: response)
    monkeypatch.setattr(
        downloader, "_metadata", lambda _: {"url": "https://example.org/archive.zip"}
    )
    with pytest.raises(OSError, match="integrity"):
        downloader.download_resource("id", tmp_path)
    assert archive.read_bytes() == original


def test_directory_source_and_output_tracking(tmp_path):
    gml = tmp_path / "udx/bldg/one.gml"
    gml.parent.mkdir(parents=True)
    gml.write_bytes(b"abc")
    product = tmp_path / "product.parquet"
    product.touch()
    entry = {"citygml": str(tmp_path)}
    register_products(entry, {"parquet": str(product)}, provenance(entry), {"split": 1})
    assert prebuild_status(entry)["parquet"] == "current"
    assert prebuild_status(entry, options={"split": 2})["parquet"] == "stale"
    entry["_prebuild"]["parquet"]["schema"] += 1
    assert prebuild_status(entry)["parquet"] == "stale"
    entry["_prebuild"]["parquet"]["schema"] -= 1
    gml.write_bytes(b"longer")
    assert prebuild_status(entry)["parquet"] == "stale"
    register_products(entry, {"parquet": str(product)}, provenance(entry), {})
    product.unlink()
    assert prebuild_status(entry)["parquet"] == "stale"


def test_water_prebuild_provenance(registry, tmp_path):
    from tests.test_parser import SURFACE

    source = tmp_path / "udx/wtr/water.gml"
    source.parent.mkdir(parents=True)
    source.write_text(
        f"""<core:CityModel xmlns:core="http://www.opengis.net/citygml/2.0"
        xmlns:gml="http://www.opengis.net/gml"
        xmlns:wtr="http://www.opengis.net/citygml/waterbody/2.0">
        <gml:boundedBy><gml:Envelope srsName="http://www.opengis.net/def/crs/EPSG/0/6697"/></gml:boundedBy>
        <core:cityObjectMember><wtr:WaterBody gml:id="lake">
        <wtr:lod1MultiSurface><gml:MultiSurface>{SURFACE}</gml:MultiSurface></wtr:lod1MultiSurface>
        </wtr:WaterBody></core:cityObjectMember>
        </core:CityModel>""",
        encoding="utf8",
    )
    installer.install_dataset(TAIJI, local=tmp_path)
    prebuild(TAIJI, types=["wtr"], split=1)
    record = Config().datasets[TAIJI]
    assert Path(record["parquet"]["wtr"]).exists()
    assert record["_prebuild"]["parquet"]["options"]["types"] == ["wtr"]
    assert installer.dataset_status(TAIJI)["prebuild"] == {
        "parquet": "current",
        "cityobjects": "current",
    }
    source.unlink()
    assert installer.dataset_status(TAIJI)["prebuild"]["parquet"] == "stale"
    installer.uninstall_dataset(TAIJI, formats=["parquet"], keep_files=True)
    assert "parquet" not in Config().datasets[TAIJI]["_prebuild"]
