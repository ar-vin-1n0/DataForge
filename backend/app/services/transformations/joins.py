from collections import defaultdict

from app.services.imports import MAX_ROWS

from .cleaning import identity
from .columns import require


def apply(schema, rows, step, right_schema, right):
    if step.op == "merge":
        if schema != right_schema:
            raise ValueError("Merge requires matching column names and types")
        return rows + right
    require(schema, step.left_key)
    require(right_schema, step.right_key)
    names = {k: (f"right_{k}" if k in schema else k) for k in right_schema}
    if (
        set(names.values()) & schema.keys()
        or len(set(names.values())) != len(names)
        or any(len(k) > 150 for k in names.values())
    ):
        raise ValueError("Rename conflicting join columns first")
    schema.update({names[k]: v for k, v in right_schema.items()})
    index = defaultdict(list)
    for row in right:
        if row.get(step.right_key) is not None:
            index[identity(row[step.right_key])].append(row)
    result = []
    for row in rows:
        matches = index.get(identity(row.get(step.left_key)), ())
        for match in matches or ([{}] if step.mode == "left" else []):
            if len(result) >= MAX_ROWS:
                raise ValueError("Join exceeds row limit")
            result.append({**row, **{new: match.get(k) for k, new in names.items()}})
    return result
