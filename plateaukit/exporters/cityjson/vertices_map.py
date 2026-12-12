class VerticesMap:
    """Deduplicate vertices in insertion order with one dictionary lookup."""

    def __init__(self):
        self.index_by_vertex: dict[tuple[float, float, float], int] = {}

    @property
    def counter(self):
        return len(self.index_by_vertex)

    def to_index(self, vertex: tuple[float, float, float]):
        return self.index_by_vertex.setdefault(vertex, len(self.index_by_vertex))

    @property
    def vertices(self):
        return list(self.index_by_vertex)

    def __contains__(self, vertex):
        return vertex in self.index_by_vertex
