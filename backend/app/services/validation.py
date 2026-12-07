from collections import Counter

from app.services.schema_detection import kind
from app.services.transformations.cleaning import identity, missing


def inspect(schema, records, rules):
    duplicates = Counter(identity(r.data) for r in records)
    unique = {
        rule.id: Counter(identity(r.data.get(rule.definition["column"])) for r in records)
        for rule in rules
        if rule.definition["kind"] == "unique"
    }
    for row in records:
        issues = []
        data = row.data
        if duplicates[identity(data)] > 1:
            issues.append({"code": "duplicate"})
        for name in data.keys() - schema.keys():
            issues.append({"code": "unknown_column", "column": name})
        for name, expected in schema.items():
            value = data.get(name)
            if missing(value):
                issues.append({"code": "missing", "column": name})
            if (
                value is not None
                and expected not in ("json", kind(value))
                and not (expected == "number" and kind(value) == "integer")
            ):
                issues.append({"code": "type", "column": name})
        for rule in rules:
            config = rule.definition
            name = config["column"]
            value = data.get(name)
            op = config["kind"]
            if op == "required":
                failed = missing(value)
            elif missing(value):
                continue
            elif op == "unique":
                failed = unique[rule.id][identity(value)] > 1
            elif op == "one_of":
                failed = all(identity(value) != identity(v) for v in config["values"])
            else:
                failed = type(value) not in (float, int) or (
                    value < config["value"] if op == "min" else value > config["value"]
                )
            if failed:
                issues.append({"code": op, "column": name, "rule_id": str(rule.id)})
        if issues:
            yield row, issues
