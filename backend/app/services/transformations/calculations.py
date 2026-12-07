import operator

from .columns import fresh, require


def numeric(value):
    if type(value) not in (int, float):
        raise ValueError("Expected a number")
    return value


def apply(schema, rows, step):
    require(schema, step.left, step.right)
    fresh(schema, step.output)
    fn = {
        "add": operator.add,
        "subtract": operator.sub,
        "multiply": operator.mul,
        "divide": operator.truediv,
    }[step.operator]
    for row in rows:
        a, b = row.get(step.left), row.get(step.right)
        row[step.output] = None if a is None or b is None else fn(numeric(a), numeric(b))
    schema[step.output] = "number"
    return rows
