import json


def distinct(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def parse_json(content):
    rows = json.loads(content, object_pairs_hook=distinct)
    if not isinstance(rows, list):
        raise ValueError("Expected a JSON array of objects")
    return rows
