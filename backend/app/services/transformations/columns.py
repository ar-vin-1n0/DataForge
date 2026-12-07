def require(schema, *names):
    if any(name not in schema for name in names):
        raise ValueError("Unknown column")


def fresh(schema, name):
    if name in schema:
        raise ValueError("Output column already exists")


def apply(schema, rows, step):
    require(schema, step.column)
    if step.op == "rename":
        fresh(schema, step.new_name)
        schema[step.new_name] = schema[step.column]
    del schema[step.column]
    for row in rows:
        if step.column in row:
            value = row.pop(step.column)
            if step.op == "rename":
                row[step.new_name] = value
    return rows
