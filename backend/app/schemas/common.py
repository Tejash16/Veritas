"""Shared data-shape helpers."""


def normalize_excel_values(raw) -> dict:
    """Normalize the historical excel_values int-vs-list confusion.

    Canonical internal shape is {"count": int, "values": list}. Accepts the
    legacy int (a count), a legacy list of values, an already-normalized dict,
    or None.
    """
    if isinstance(raw, dict):
        values = list(raw.get("values") or [])
        count = raw.get("count")
        return {"count": int(count) if count is not None else len(values), "values": values}
    if isinstance(raw, bool):
        return {"count": 0, "values": []}
    if isinstance(raw, int):
        return {"count": raw, "values": []}
    if isinstance(raw, list):
        return {"count": len(raw), "values": raw}
    return {"count": 0, "values": []}
