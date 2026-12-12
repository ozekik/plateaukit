"""Translate catalog records into the stable IDs used by the CLI and installer."""


def build_city_list(records):
    result = []
    for record in records:
        entry = record.copy()
        if entry.pop("default", False) or entry.get("latest"):
            result.append(entry.copy())
        entry.pop("latest", None)
        entry["dataset_id"] += f".v{entry['spec']}"
        result.append(entry)
    return result


def find_dataset(dataset_id: str):
    from .list import city_list

    return next((city for city in city_list if city["dataset_id"] == dataset_id), None)


def require_dataset(dataset_id: str):
    if not dataset_id:
        raise RuntimeError("Missing dataset_id")
    city = find_dataset(dataset_id)
    if not city:
        raise RuntimeError("Invalid dataset name")
    return city
