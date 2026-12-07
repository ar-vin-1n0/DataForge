from .calculations import numeric
from .cleaning import identity
from .columns import require


def apply(schema, rows, step):
    require(schema, step.group_by, step.column)
    if step.group_by == step.output:
        raise ValueError("Group and output columns must differ")
    groups = {}
    for row in rows:
        group = row.get(step.group_by)
        state = groups.setdefault(identity(group), [group, 0, 0])
        value = row.get(step.column)
        if value is not None:
            state[1] += 1
            if step.function != "count":
                state[2] += numeric(value)
    group_kind = schema[step.group_by]
    schema.clear()
    schema.update(
        {
            step.group_by: group_kind,
            step.output: "integer" if step.function == "count" else "number",
        }
    )
    result = []
    for group, count, total in groups.values():
        value = (
            count
            if step.function == "count"
            else (total if step.function == "sum" else total / count if count else None)
        )
        result.append({step.group_by: group, step.output: value})
    return result
