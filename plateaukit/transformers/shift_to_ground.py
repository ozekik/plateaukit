"""Translate each selected object's geometry by its common lowest elevation."""

from plateaukit.readers.citygml.ir_models import IRDocument

from .geometry import GeometryTransformer


def _heights(node):
    if node and isinstance(node[0], (float, int)):
        yield node[2]
    else:
        for item in node:
            yield from _heights(item)


def _shift(node, offset):
    if node and isinstance(node[0], (float, int)):
        return node[0], node[1], node[2] - offset
    return [_shift(item, offset) for item in node]


class ShiftToGroundTransformer(GeometryTransformer):
    def transform_document(self, document: IRDocument):
        for obj in document.city_objects:
            minimum = min(
                (z for geom in obj.geometry for z in _heights(geom.boundaries)),
                default=0,
            )
            if minimum:
                for geom in obj.geometry:
                    geom.boundaries = _shift(geom.boundaries, minimum)
        return document
