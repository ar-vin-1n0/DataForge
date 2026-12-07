from .cleaning import identity
from .columns import require


def apply(schema, rows, step):
    require(schema, step.column)
    return [row for row in rows if identity(row.get(step.column)) == identity(step.equals)]
