"""Tests for loading a project's ``build.py``."""

import sys
import tempfile
import unittest
from pathlib import Path

from sedaia_build.errors import ConfigurationError
from sedaia_build.loader import load_project
from sedaia_build.project import Project

FIXTURE = Path(__file__).parent / "fixtures" / "sample_extension"


class LoaderTests(unittest.TestCase):
    def write_build(self, folder: str, text: str) -> Path:
        path = Path(folder) / "build.py"
        path.write_text(text, encoding="utf-8")
        return path

    def test_loads_the_fixture_from_its_folder(self) -> None:
        project = load_project(FIXTURE)
        self.assertIsInstance(project, Project)
        self.assertEqual(project.root, FIXTURE.resolve())
        self.assertIn("build", project.tasks)

    def test_loads_from_the_build_file_path(self) -> None:
        project = load_project(str(FIXTURE / "build.py"))
        self.assertEqual(project.root, FIXTURE.resolve())

    def test_build_logic_import_works(self) -> None:
        project = load_project(FIXTURE)
        self.assertEqual([task.name for task in project.tasks], [
            "broken", "build", "bundle", "env", "hello", "manifest", "no-description", "validate"
        ])

    def test_sys_path_is_restored_after_success(self) -> None:
        before = list(sys.path)
        load_project(FIXTURE)
        self.assertEqual(sys.path, before)

    def test_sys_path_is_restored_when_build_py_raises(self) -> None:
        before = list(sys.path)
        with tempfile.TemporaryDirectory() as folder:
            self.write_build(folder, "raise RuntimeError('boom')\n")
            with self.assertRaisesRegex(RuntimeError, "boom"):
                load_project(folder)
        self.assertEqual(sys.path, before)

    def test_project_root_is_first_on_sys_path_while_loading(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            self.write_build(
                folder,
                "import sys\n"
                "from sedaia_build import Project\n"
                "project = Project(__file__)\n"
                "FIRST = sys.path[0]\n",
            )
            project = load_project(folder)
            self.assertIsInstance(project, Project)
            self.assertEqual(Path(sys.modules["sedaia_build_project"].FIRST), Path(folder).resolve())

    def test_missing_project_is_a_configuration_error(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ConfigurationError, "no build.py in "):
                load_project(folder)

    def test_missing_project_variable_is_a_configuration_error(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = self.write_build(folder, "x = 1\n")
            with self.assertRaises(ConfigurationError) as caught:
                load_project(folder)
            self.assertIn(str(path.resolve()), str(caught.exception))

    def test_wrong_type_of_project_is_a_configuration_error(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            self.write_build(folder, "project = 'not a project'\n")
            with self.assertRaises(ConfigurationError):
                load_project(folder)


if __name__ == "__main__":
    unittest.main()
