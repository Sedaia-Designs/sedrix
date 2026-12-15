"""Tests for loading a project's ``build.py``."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sedrix.errors import ConfigurationError
from sedrix.loader import load_project
from sedrix.project import Project

FIXTURE = Path(__file__).parent / "fixtures" / "sample_extension"


class LoaderTests(unittest.TestCase):
    def setUp(self) -> None:
        sys.modules.pop("sedrix_project", None)
        self.addCleanup(sys.modules.pop, "sedrix_project", None)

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
                "from sedrix import Project\n"
                "project = Project(__file__)\n"
                "FIRST = sys.path[0]\n",
            )
            project = load_project(folder)
            self.assertIsInstance(project, Project)
            self.assertEqual(Path(sys.modules["sedrix_project"].FIRST), Path(folder).resolve())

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

    def test_an_edit_with_the_same_size_and_mtime_is_not_hidden(self) -> None:
        template = 'from sedrix import Project\nproject = Project(__file__)\nVALUE = "{}"\n'
        with tempfile.TemporaryDirectory() as folder:
            path = self.write_build(folder, template.format("aaaa"))
            stat = path.stat()
            load_project(folder)
            self.assertEqual(sys.modules["sedrix_project"].VALUE, "aaaa")
            path.write_text(template.format("bbbb"), encoding="utf-8")
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            self.assertEqual(path.stat().st_size, stat.st_size)
            self.assertEqual(path.stat().st_mtime_ns, stat.st_mtime_ns)
            load_project(folder)
            self.assertEqual(sys.modules["sedrix_project"].VALUE, "bbbb")

    def test_no_pycache_is_written_next_to_build_py(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            self.write_build(folder, "from sedrix import Project\nproject = Project(__file__)\n")
            load_project(folder)
            self.assertFalse((Path(folder) / "__pycache__").exists())

    def test_syntax_error_names_build_py_and_the_line(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = self.write_build(folder, "x = 1\ny = (\n")
            with self.assertRaises(SyntaxError) as caught:
                load_project(folder)
            self.assertEqual(caught.exception.filename, str(path.resolve()))
            self.assertEqual(caught.exception.lineno, 2)
            self.assertNotIn("sedrix_project", sys.modules)

    def test_exception_from_build_py_leaves_no_module_behind(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            self.write_build(folder, "raise RuntimeError('boom')\n")
            with self.assertRaisesRegex(RuntimeError, "boom"):
                load_project(folder)
        self.assertNotIn("sedrix_project", sys.modules)

    def test_unreadable_build_py_is_a_configuration_error(self) -> None:
        before = list(sys.path)
        with tempfile.TemporaryDirectory() as folder:
            path = self.write_build(folder, "x = 1\n")
            with mock.patch.object(Path, "read_bytes", side_effect=PermissionError(13, "Permission denied")):
                with self.assertRaises(ConfigurationError) as caught:
                    load_project(folder)
            self.assertIn(str(path.resolve()), str(caught.exception))
            self.assertIn("Permission denied", str(caught.exception))
        self.assertEqual(sys.path, before)
        self.assertNotIn("sedrix_project", sys.modules)


if __name__ == "__main__":
    unittest.main()
