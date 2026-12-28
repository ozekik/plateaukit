"""Resolve a CKAN resource and download it independently of installation state."""

import hashlib
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlparse
from zipfile import BadZipFile, ZipFile

import requests
from rich.progress import wrap_file

API_URL = "https://www.geospatial.jp/ckan/api/3"


def _metadata(resource_id: str) -> dict:
    with requests.get(
        f"{API_URL}/action/resource_show", params={"id": resource_id}, timeout=30
    ) as response:
        response.raise_for_status()
        try:
            data = response.json()
        except requests.exceptions.JSONDecodeError as exc:
            raise requests.RequestException(
                f"Expected JSON from CKAN at {response.url} (HTTP {response.status_code})"
            ) from exc
        if not data["success"]:
            raise RuntimeError("Failed to download")
        return data["result"]


def resource_url(resource_id: str) -> str:
    return _metadata(resource_id)["url"]


def _verify_download(path, metadata):
    size = path.stat().st_size
    if not size or (metadata.get("size") and size != int(metadata["size"])):
        raise OSError("Download size mismatch")
    digest = (metadata.get("hash") or "").lower().split(":")[-1]
    algorithm = {32: "md5", 40: "sha1", 64: "sha256", 128: "sha512"}.get(len(digest))
    if algorithm:
        with path.open("rb") as payload:
            if hashlib.file_digest(payload, algorithm).hexdigest() != digest:
                raise OSError("Download checksum mismatch")
    if path.suffix.lower() == ".zip":
        try:
            with ZipFile(path) as archive:
                if not archive.namelist() or archive.testzip() is not None:
                    raise OSError("Failed ZIP integrity check")
        except BadZipFile as exc:
            raise OSError("Invalid ZIP archive") from exc


def _display_path(path: Path) -> Path:
    try:
        return Path("~") / path.relative_to(Path.home())
    except ValueError:
        return path


def download_resource(resource_id, dest="/tmp"):
    metadata = _metadata(resource_id)
    file_url = metadata["url"]
    name = Path(urlparse(file_url).path).name
    if name in {"", ".."}:
        raise ValueError("Missing resource filename")
    destination = Path(dest) / name
    print(f"Download file as: {_display_path(destination)}")

    # Never replace an existing dataset with an interrupted download.
    with requests.get(file_url, stream=True, timeout=120) as response:
        response.raise_for_status()
        total = int(response.headers.get("Content-Length", -1))
        with TemporaryDirectory(dir=dest) as staging:
            temporary = Path(staging) / name
            with (
                temporary.open("wb") as output,
                wrap_file(
                    response.raw, total=total, description="Downloading..."
                ) as raw,
            ):
                shutil.copyfileobj(raw, output)
                if total >= 0 and output.tell() != total:
                    raise OSError("Incomplete download")
            _verify_download(temporary, metadata)
            temporary.replace(destination)
    return str(destination)
