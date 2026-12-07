from types import SimpleNamespace
from unittest import TestCase
from uuid import uuid4

from app.services.validation import inspect


class QualityTest(TestCase):
    def test_schema_types_and_custom_rules(self):
        def rule(kind, column, **options):
            return SimpleNamespace(
                id=uuid4(), definition={"kind": kind, "column": column, **options}
            )

        rules = [
            rule("unique", "n"),
            rule("required", "label"),
            rule("one_of", "label", values=["OK"]),
            rule("max", "n", value=0),
        ]
        records = [
            SimpleNamespace(data=row)
            for row in [
                {"n": 1, "label": " "},
                {"n": 1.0, "label": "wrong", "extra": True},
                {"n": True, "label": "OK"},
            ]
        ]
        issues = [
            {i["code"] for i in errors}
            for _, errors in inspect({"n": "number", "label": "text"}, records, rules)
        ]
        self.assertEqual(
            issues,
            [
                {"unique", "missing", "required", "max"},
                {"unknown_column", "one_of", "unique", "max"},
                {"type", "max"},
            ],
        )
