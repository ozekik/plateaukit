"""Resolve a CKAN resource and download it independently of installation state."""

import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlparse

import requests
from rich.progress import wrap_file

API_URL = "https://www.geospatial.jp/ckan/api/3"


def resource_url(resource_id: str) -> str:
    with requests.get(
        f"{API_URL}/action/resource_show", params={"id": resource_id}, timeout=30
    ) as response:
        data = response.json()
        if not data["success"]:
            raise RuntimeError("Failed to download")
        response.raise_for_status()
        return data["result"]["url"]


def _display_path(path: Path) -> Path:
    try:
        return Path("~") / path.relative_to(Path.home())
    except ValueError:
        return path


def download_resource(resource_id, dest="/tmp"):
    file_url = resource_url(resource_id)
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
            temporary.replace(destination)
    return str(destination)
