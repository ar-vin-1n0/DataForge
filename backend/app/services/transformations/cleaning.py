from app.services.schema_detection import check

from .columns import require


def identity(value):
    # PostgreSQL JSONB treats numeric 1 and 1.0 alike, but distinguishes true.
    if isinstance(value, dict):
        return ("object", tuple((k, identity(v)) for k, v in sorted(value.items())))
    if isinstance(value, list):
        return ("array", tuple(map(identity, value)))
    if type(value) in (int, float):
        return ("number", value)
    return (type(value).__name__, value)


def missing(value):
    return value is None or isinstance(value, str) and not value.strip()


def apply(schema, rows, step):
    if step.op == "fill":
        require(schema, step.column)
        check({step.column: step.value}, schema)
        for row in rows:
            if missing(row.get(step.column)):
                row[step.column] = step.value
        return rows
    require(schema, *step.keys)
    seen = set()
    result = []
    for row in rows:
        key = identity([row.get(k) for k in step.keys] if step.keys else row)
        if key not in seen:
            seen.add(key)
            result.append(row)
    return result
