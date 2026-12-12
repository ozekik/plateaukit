"""Notebook and browser integrations, imported only when selected."""

import json
import sys
import tempfile


def is_colab():
    return "google.colab.output" in sys.modules


def _view(frame):
    if frame.empty:
        raise ValueError(
            "Cannot display an empty area. Check your selection or bounds."
        )
    from pydeck.data_utils import compute_view

    x0, y0, x1, y1 = frame.total_bounds
    view = compute_view([(x0, y0), (x1, y1)], view_proportion=1)
    view.pitch = 45
    return view


def _layer(backend, frame, opacity, color, elevation):
    return backend.Layer(
        "GeoJsonLayer",
        data=frame,
        filled=True,
        get_fill_color=color,
        opacity=opacity,
        extruded=True,
        get_elevation=elevation,
        pickable=True,
        auto_highlight=True,
    )


def _tooltip_style():
    return {"font-family": "sans-serif", "font-size": "8px", "color": "white"}


def pydeck(frame, opacity):
    import pydeck as backend

    layer = _layer(
        backend,
        frame,
        opacity,
        "fill_color || color || [255, 255, 255]",
        "measuredHeight",
    )
    return backend.Deck(
        layers=[layer],
        initial_view_state=_view(frame),
        tooltip={"style": _tooltip_style()},
    )


def ipydeck_data(frame):
    """Convert NumPy properties to JSON values before ipydeck calls to_json()."""
    import numpy as np

    def encode(value):
        if isinstance(value, (np.ndarray, np.generic)):
            return value.tolist()
        raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")

    return json.loads(frame.to_json(default=encode))


def ipydeck(frame, opacity):
    import ipydeck as backend

    view = _view(frame)
    state = backend.ViewState(
        longitude=view.longitude,
        latitude=view.latitude,
        zoom=view.zoom,
        min_zoom=view.min_zoom,
        max_zoom=view.max_zoom,
        pitch=view.pitch,
        bearing=view.bearing,
    )
    layer = _layer(
        backend,
        ipydeck_data(frame),
        opacity,
        "@@=(properties.fill_color || properties.color || [255, 255, 255])",
        "@@=properties.measuredHeight",
    )
    return backend.Deck(layers=[layer], initial_view_state=state)


def show_pydeck(deck):
    deck._tooltip = {"html": "<b>ID:</b> {buildingId}", "style": _tooltip_style()}
    if getattr(sys.modules["builtins"], "__IPYTHON__", False):
        return deck.to_html()
    with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as fp:
        deck.to_html(fp.name, open_browser=True)


def show_ipydeck(area):
    from plateaukit.core.widgets.interactive_deck import InteractiveDeck

    deck = InteractiveDeck(area.gdf)
    area.selection = deck.selection
    return deck.deck if is_colab() else deck.widget


def show_cityview(area, **kwargs):
    from plateaukit.core.widgets.cityview_widget import CityViewWidget

    return CityViewWidget(area, **kwargs).widget
