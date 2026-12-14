"""Tests for `Version`."""

import random
import unittest

from sedaia_build.errors import SedaiaBuildError, VersionError
from sedaia_build.version import Version


class DisplayVersionTests(unittest.TestCase):
    def test_formats(self):
        cases = {
            "7.5.0": "7.5.0",
            "7.5.0-rc.4": "7.5.0 RC4",
            "4.0.0-beta.1": "4.0.0 Beta 1",
            "4.0.0-alpha": "4.0.0 Alpha",
            "4.0.0-beta.1+build.7": "4.0.0 Beta 1",
        }
        for version, expected in cases.items():
            with self.subTest(version=version):
                self.assertEqual(Version(version).display, expected)


class BaseTests(unittest.TestCase):
    def test_drops_prerelease_and_build(self):
        for text in ("7.5.0-rc.4", "7.5.0+build.1", "7.5.0-rc.4+build.1", "7.5.0"):
            with self.subTest(text=text):
                base = Version(text).base
                self.assertIsInstance(base, Version)
                self.assertEqual(str(base), "7.5.0")
                self.assertFalse(base.is_prerelease)
                self.assertIsNone(base.build)


class ParseTests(unittest.TestCase):
    def test_rejects_non_semantic_versions(self):
        for text in ("1.2", "R7.5", "", "v1.0.0", "01.0.0", "1.0.0-a..b", "1.0.0-01", "1.0.0\n", "\u0661.0.0"):
            with self.subTest(text=text):
                with self.assertRaises(VersionError):
                    Version(text)

    def test_message_names_the_value(self):
        with self.assertRaises(VersionError) as caught:
            Version("R7.5")
        self.assertEqual(str(caught.exception), "'R7.5' is not a semantic version")
        self.assertIsInstance(caught.exception, SedaiaBuildError)

    def test_parts(self):
        version = Version("4.10.2-beta.2+build.5")
        self.assertEqual((version.major, version.minor, version.patch), (4, 10, 2))
        self.assertEqual(version.prerelease, "beta.2")
        self.assertEqual(version.build, "build.5")
        self.assertTrue(version.is_prerelease)

    def test_release_has_no_optional_parts(self):
        version = Version("1.2.3")
        self.assertIsNone(version.prerelease)
        self.assertIsNone(version.build)
        self.assertFalse(version.is_prerelease)

    def test_build_only_is_not_a_prerelease(self):
        self.assertFalse(Version("1.2.3+build.1").is_prerelease)


class ValueTests(unittest.TestCase):
    def test_equality_ignores_build_metadata(self):
        self.assertEqual(Version("1.0.0+a"), Version("1.0.0+b"))
        self.assertEqual(Version("1.0.0-rc.1+a"), Version("1.0.0-rc.1"))
        self.assertNotEqual(Version("1.0.0-rc.1"), Version("1.0.0-rc.2"))
        self.assertNotEqual(Version("1.0.0"), Version("1.0.0-rc.1"))

    def test_comparing_with_other_types(self):
        self.assertNotEqual(Version("1.0.0"), "1.0.0")
        with self.assertRaises(TypeError):
            _ = Version("1.0.0") < "2.0.0"  # pyright: ignore[reportOperatorIssue]

    def test_equal_versions_hash_alike(self):
        versions = {Version("1.0.0+a"), Version("1.0.0+b"), Version("1.0.0"), Version("1.0.1")}
        self.assertEqual(len(versions), 2)

    def test_str_and_repr(self):
        version = Version("4.0.0-beta.2+x")
        self.assertEqual(str(version), "4.0.0-beta.2+x")
        self.assertEqual(repr(version), "Version('4.0.0-beta.2+x')")

    def test_is_immutable(self):
        version = Version("1.0.0")
        with self.assertRaises(AttributeError):
            version.major = 2  # pyright: ignore[reportAttributeAccessIssue]
        with self.assertRaises(AttributeError):
            version.extra = 1  # pyright: ignore[reportAttributeAccessIssue]
        with self.assertRaises(AttributeError):
            del version.major  # pyright: ignore[reportAttributeAccessIssue]


class OrderingTests(unittest.TestCase):
    CHAIN = (
        "1.0.0-alpha",
        "1.0.0-alpha.1",
        "1.0.0-alpha.beta",
        "1.0.0-beta",
        "1.0.0-beta.2",
        "1.0.0-beta.11",
        "1.0.0-rc.1",
        "1.0.0",
    )

    def test_each_adjacent_pair(self):
        for lower, higher in zip(self.CHAIN, self.CHAIN[1:]):
            with self.subTest(lower=lower, higher=higher):
                a, b = Version(lower), Version(higher)
                self.assertTrue(a < b)
                self.assertTrue(a <= b)
                self.assertTrue(b > a)
                self.assertTrue(b >= a)
                self.assertFalse(b < a)

    def test_sorting_a_shuffled_chain(self):
        versions = [Version(text) for text in self.CHAIN]
        random.Random(1234).shuffle(versions)
        self.assertEqual([str(v) for v in sorted(versions)], list(self.CHAIN))

    def test_numeric_parts_compare_numerically(self):
        self.assertGreater(Version("1.10.0"), Version("1.9.0"))
        self.assertGreater(Version("1.0.10"), Version("1.0.9"))
        self.assertGreater(Version("10.0.0"), Version("9.9.9"))

    def test_build_metadata_is_ignored(self):
        self.assertFalse(Version("1.0.0+a") < Version("1.0.0+b"))
        self.assertTrue(Version("1.0.0+a") <= Version("1.0.0+b"))


if __name__ == "__main__":
    unittest.main()
