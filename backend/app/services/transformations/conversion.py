import json
import math

from .columns import require


def convert(value, target):
    if value is None or target == "json":
        return value
    if target == "text":
        return (
            value
            if isinstance(value, str)
            else json.dumps(value, sort_keys=True, separators=(",", ":"))
        )
    if target == "boolean":
        if str(value).lower() in ("true", "false"):
            return str(value).lower() == "true"
    elif type(value) in (int, float, str):
        if target == "integer":
            if not isinstance(value, float) or value.is_integer():
                return int(value)
        elif target == "number":
            converted = float(value)
            if math.isfinite(converted):
                return converted
    raise ValueError("Value cannot be converted")


def apply(schema, rows, step):
    require(schema, step.column)
    for row in rows:
        if step.column in row:
            row[step.column] = convert(row[step.column], step.kind)
    schema[step.column] = step.kind
    return rows
