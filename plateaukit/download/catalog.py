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


def catalog_status(dataset_id: str, record: dict):
    """Compare the installed edition and CKAN ID without network access."""
    from .list import city_list

    city = find_dataset(dataset_id)
    if not city:
        return {"catalog": "unlisted", "latest": None, "changes": []}
    latest = next(
        (
            r
            for r in city_list
            if r.get("latest") and r["city_name"] == city["city_name"]
        ),
        city,
    )
    changes = []
    spec = record.get("_spec", "2")
    if latest["version"] > city["version"]:
        changes.append("year")
    if city["spec"] != spec or int(latest["spec"]) > int(spec):
        changes.append("spec")
    resource = record.get("_resource_id")
    if resource and resource != city["citygml"]:
        changes.append("resource")
    return {
        "catalog": "outdated" if changes else ("current" if resource else "unverified"),
        "latest": latest["dataset_id"],
        "changes": changes,
    }
