import json
from collections import defaultdict
from pathlib import Path
from pydantic import BaseModel, Field, PrivateAttr

from platformdirs import user_config_dir, user_data_dir
from pydantic import __version__ as pydantic_version


def _get_data_items(entry: dict[str, str]):
    return dict(filter(lambda x: not x[0].startswith("_"), entry.items()))


def _sort_dataset_entry(entry: dict[str, str]):
    metadata_items = list(filter(lambda x: x[0].startswith("_"), entry.items()))
    data_items = list(filter(lambda x: not x[0].startswith("_"), entry.items()))

    metadata_items.sort(key=lambda x: x[0])
    data_items.sort(key=lambda x: x[0])

    return dict(metadata_items + data_items)


class Config(BaseModel):
    """Persistent dataset index shared by the CLI and Python API."""

    path: str
    datasets: dict[str, dict] = Field(default_factory=dict)
    _data_dir: str = PrivateAttr(default=str(Path(user_data_dir("plateaukit"), "data")))

    def __init__(self, **kwargs):
        path = kwargs.pop("path", None)
        if path is None:
            path = Path(user_config_dir("plateaukit"), "config.json")
            path.parent.mkdir(parents=True, exist_ok=True)
        path = Path(path).resolve()
        super().__init__(path=str(path), **kwargs)
        Path(self._data_dir).mkdir(parents=True, exist_ok=True)
        content = path.read_text(encoding="utf-8") if path.exists() else ""
        self.datasets = defaultdict(
            dict, json.loads(content or "{}").get("datasets", {})
        )

    @property
    def data_dir(self):
        return self._data_dir

    def save(self):
        options = dict(indent=2, exclude_none=True, exclude={"path"})
        if pydantic_version.startswith("1"):
            content = self.json(ensure_ascii=False, **options)
        else:
            content = self.model_dump_json(**options)
        Path(self.path).write_text(content, encoding="utf-8")


if pydantic_version.startswith("1"):
    ConfigV1 = Config
else:
    ConfigV2 = Config
