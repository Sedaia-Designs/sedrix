import importlib
import unittest


class ImportTest(unittest.TestCase):
    def test_package_is_importable(self) -> None:
        module = importlib.import_module("sedrix.core")
        self.assertEqual(module.__name__, "sedrix.core")


if __name__ == "__main__":
    unittest.main()
