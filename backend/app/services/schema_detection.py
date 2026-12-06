import json
import math
import re

from fastapi import HTTPException


def scalar(value):
    if not isinstance(value, str):
        return value
    if value == "":
        return None
    if value.lower() in ("true", "false"):
        return value.lower() == "true"
    if re.fullmatch(r"-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?", value):
        return json.loads(value)
    return value


def kind(value):
    return {bool: "boolean", int: "integer", float: "number", str: "text"}.get(type(value), "json")


def validate_json(value):
    # PostgreSQL JSONB rejects NUL, lone surrogates and non-finite numbers.
    if isinstance(value, str):
        value.encode("utf8")
        if "\x00" in value:
            raise ValueError("Invalid character")
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Expected a finite number")
    elif isinstance(value, dict):
        for k, v in value.items():
            validate_json(k)
            validate_json(v)
    elif isinstance(value, list):
        for item in value:
            validate_json(item)


def detect(rows):
    types = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Expected record objects")
        validate_json(row)
        for key, value in row.items():
            if not key.strip() or key.strip() != key or len(key) > 150:
                raise ValueError("Invalid column name")
            found = types.setdefault(key, set())
            if value is not None:
                found.add(kind(value))
        if len(types) > 256:
            raise ValueError("Too many columns")
    if not types:
        raise ValueError("No columns found")
    return {
        key: next(iter(found))
        if len(found) == 1
        else ("number" if found and found <= {"integer", "number"} else "json")
        for key, found in types.items()
    }


def check(data, columns):
    try:
        validate_json(data)
    except (ValueError, RecursionError):
        raise HTTPException(422, "Unsupported JSON value")
    for key, value in data.items():
        if key not in columns or (
            value is not None
            and columns[key] not in ("json", kind(value))
            and not (columns[key] == "number" and kind(value) == "integer")
        ):
            raise HTTPException(422, "Unknown column or incompatible value")
