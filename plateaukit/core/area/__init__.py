from functools import cached_property
from os import PathLike
from typing import Literal, TextIO

from plateaukit.core.area import _display
from plateaukit.core.area._export import to_cityjson, to_geojson
from plateaukit.core.layer import BaseLayer, GeoDataFrameLayer


class Area:
    """This class represents an area of interest."""

    layers: dict[str, BaseLayer]

    def __init__(
        self,
        layer_or_layers: BaseLayer | dict[str, BaseLayer],
        *,
        base_layer_name: str = "bldg",
    ) -> None:
        """Initialize an area of interest.

        Args:
            layer_or_layers: Layer or a dictionary of layers.
            base_layer_name: Name of the base layer. Default is "bldg".
        """
        if isinstance(layer_or_layers, BaseLayer):
            base_layer = layer_or_layers
            layers = {base_layer_name: base_layer}
        elif isinstance(layer_or_layers, dict):
            if base_layer_name is None:
                raise ValueError(
                    "base_layer_name is required when layer_or_layers is a dictionary"
                )
            layers = layer_or_layers
            if not layers:
                raise ValueError("An area must contain at least one layer")
            if base_layer_name == "bldg" and base_layer_name not in layers:
                base_layer_name = next(iter(layers))
            base_layer = layers[base_layer_name]

        self.layers = layers
        self.base_layer = base_layer
        self.base_layer_name = base_layer_name

        self._datasets: list[str] | None = None
        self._terrain_bbox: tuple[float, ...] | None = None

    @cached_property
    def terrain(self):
        """Load terrain on demand for a single dataset and its requested bbox.

        Polygon selections use the bounding rectangle, not a polygon mask.
        This is independent of the extent of the selected building footprints.
        """
        from plateaukit.core.dataset import Dataset

        if not self._datasets or len(self._datasets) != 1:
            raise ValueError("Terrain requires an area from a single dataset")
        if self._terrain_bbox == ():
            raise ValueError("Terrain requires a non-empty selection extent")
        return Dataset(self._datasets[0]).get_terrain(self._terrain_bbox)

    def __repr__(self) -> str:
        return "Area()"

    def _repr_html_(self) -> str:
        """Show an inexpensive layer summary without constructing a map."""
        from html import escape

        rows = []
        for name, layer in self.layers.items():
            frame = getattr(layer, "gdf", None)
            count = f"{len(frame):,}" if frame is not None else "–"
            crs = getattr(frame, "crs", None)
            label = escape(name)
            if name == self.base_layer_name:
                label = f"<strong>{label}</strong>"
            rows.append(
                f"<tr><th>{label}</th><td>{count}</td><td>{escape(str(crs or '–'))}</td></tr>"
            )
        return (
            "<table><caption>Area</caption><thead><tr><th>Layer</th><th>Features</th><th>CRS</th>"
            "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
        )

    @property
    def gdf(self):
        if not isinstance(self.base_layer, GeoDataFrameLayer):
            raise RuntimeError("Base layer has no GeoDataFrame")
        return self.base_layer.gdf

    @gdf.setter
    def gdf(self, value):
        if not isinstance(self.base_layer, GeoDataFrameLayer):
            raise RuntimeError("Base layer has no GeoDataFrame")
        self.base_layer.gdf = value

    def get_area(self, bbox: list[float] | None = None):
        """Get the specified area from the dataset.

        Args:
            bbox: Bounding box of the area of interest.
                   If not specified, the area of the entire dataset will be returned.
        """

        layers = {name: layer.get_area(bbox) for name, layer in self.layers.items()}

        area = Area(layers, base_layer_name=self.base_layer_name)
        area._datasets = self._datasets
        area._terrain_bbox = self._terrain_bbox
        if bbox:
            if self._terrain_bbox is None:
                area._terrain_bbox = tuple(bbox)
            elif self._terrain_bbox:
                w, s, e, n = self._terrain_bbox
                w, s = max(w, bbox[0]), max(s, bbox[1])
                e, n = min(e, bbox[2]), min(n, bbox[3])
                area._terrain_bbox = (w, s, e, n) if w < e and s < n else ()
        return area

    def get_centroid(self) -> list[float]:
        """Get the centroid of the area of interest."""

        bbox = self.gdf.total_bounds
        return [(bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2]

    def pydeck(self, opacity: float = 1):
        return _display.pydeck(self.gdf, opacity)

    def ipydeck(self, opacity: float = 1):
        return _display.ipydeck(self.gdf, opacity)

    def _show_pydeck(self):
        return _display.show_pydeck(self.pydeck())

    def _show_ipydeck(self):
        return _display.show_ipydeck(self)

    def _show_cityview(self, *, mode: Literal["virtual", "map"] = "virtual", **kwargs):
        return _display.show_cityview(self, mode=mode, **kwargs)

    def show(
        self,
        renderer: Literal["pydeck", "ipydeck", "cityview"] = "ipydeck",
        embed: bool = True,
        **kwargs,
    ):
        if renderer == "pydeck":
            return self._show_pydeck()
        elif renderer == "ipydeck":
            return self._show_ipydeck()
        elif renderer == "cityview":
            return self._show_cityview(**kwargs)
        else:
            raise ValueError(f"Unknown renderer: {renderer}")

    def dict(self):
        return self.gdf.to_dict()

    def to_geojson(
        self, file: str | PathLike | TextIO | None = None, *, seq: bool = False
    ):
        """Export the area in GeoJSON format."""

        return to_geojson(self, file, seq=seq)

    def to_cityjson(
        self,
        file: str | PathLike | TextIO,
        *,
        types: list[str] | None = None,
        ground: bool = False,
        seq: bool = False,
        target_epsg: int = 4326,
        strict: bool = False,
    ):
        """Export the area in CityJSON format."""

        return to_cityjson(
            self,
            file,
            types=types,
            ground=ground,
            seq=seq,
            target_epsg=target_epsg,
            strict=strict,
        )

    def set_llm(self, llm):
        from ._llm import set_llm

        return set_llm(self, llm)

    def chat(
        self, message: str, *, output_format: Literal["map", "dataframe"] | None = "map"
    ):
        """LLM-based chat interface for the area of interest using LangChain."""

        from ._llm import chat

        return chat(self, message, output_format=output_format)

    @property
    def buildings(self):
        from plateaukit.core.models import Building

        if "bldg" in self.layers:
            frame = self.layers["bldg"].gdf
            for index in range(len(frame)):
                yield Building(frame.iloc[[index]])
