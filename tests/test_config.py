"""Tests for the validating configuration base."""

import unittest
from dataclasses import dataclass

from sedaia_build.config import Validated, non_empty_text, setting, text_list
from sedaia_build.errors import ConfigurationError


def _positive(value: object) -> None:
    if not isinstance(value, int) or value <= 0:
        raise ValueError("must be a positive integer")


@dataclass
class Sample(Validated):
    label = "demo.Sample"

    name: str | None = setting(non_empty_text, required=True)
    count: int = setting(_positive, default=1)
    note: str | None = setting(non_empty_text, nullable=True)
    tags: list[str] = setting(text_list, default_factory=list)


class ValidatedTests(unittest.TestCase):
    def test_default_constructor_works_and_required_starts_unset(self) -> None:
        sample = Sample()
        self.assertIsNone(sample.name)
        self.assertEqual(sample.count, 1)
        self.assertIsNone(sample.note)
        self.assertEqual(sample.tags, [])
        self.assertEqual(sample.missing_required(), ["name"])

    def test_defaults_are_not_shared_between_instances(self) -> None:
        first, second = Sample(), Sample()
        first.tags.append("a")
        self.assertEqual(second.tags, [])

    def test_good_values_are_accepted(self) -> None:
        sample = Sample()
        sample.name = "x"
        sample.count = 3
        sample.note = None
        sample.tags = ["a", "b"]
        self.assertEqual(sample.missing_required(), [])

    def test_bad_value_names_class_field_and_value(self) -> None:
        sample = Sample()
        with self.assertRaises(ConfigurationError) as caught:
            sample.count = 0
        self.assertEqual(
            str(caught.exception), "demo.Sample.count: must be a positive integer (got 0)"
        )
        self.assertEqual(sample.count, 1)

    def test_bad_values_are_rejected_in_the_constructor_too(self) -> None:
        with self.assertRaises(ConfigurationError):
            Sample(name="")

    def test_none_passes_for_required_and_nullable_but_not_others(self) -> None:
        sample = Sample()
        sample.name = None
        sample.note = None
        with self.assertRaisesRegex(ConfigurationError, "demo.Sample.count: must not be None"):
            sample.count = None  # type: ignore[assignment]

    def test_list_checks(self) -> None:
        sample = Sample()
        with self.assertRaisesRegex(ConfigurationError, "must be a list"):
            sample.tags = "abc"  # type: ignore[assignment]
        with self.assertRaisesRegex(ConfigurationError, "only strings"):
            sample.tags = ["a", 1]  # type: ignore[list-item]

    def test_validate_all_catches_in_place_edits(self) -> None:
        sample = Sample(name="x")
        sample.validate_all()
        sample.tags.append(5)  # type: ignore[arg-type]
        with self.assertRaisesRegex(ConfigurationError, "demo.Sample.tags"):
            sample.validate_all()

    def test_unchecked_attributes_are_plain(self) -> None:
        sample = Sample()
        sample.other = 1  # type: ignore[attr-defined]
        self.assertEqual(sample.other, 1)  # type: ignore[attr-defined]


if __name__ == "__main__":
    unittest.main()
