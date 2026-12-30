"""迁移包边界测试：环境、缓存和个人输出不能进入源码ZIP。"""

from pathlib import Path
import tempfile
import unittest
import zipfile
from tools.package_project import build_package


class PackagingTests(unittest.TestCase):
    def test_only_project_files_are_carried(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "project"
            files = {"main.py": "pass", "README.md": "说明", "models/pose.task": "model",
                     "src/a.py": "pass", "src/__pycache__/a.pyc": "cache",
                     ".venv/private.txt": "environment", "outputs/reports/private.json": "user",
                     "unknown_secret.txt": "secret"}
            for name, body in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(body, encoding="utf-8")
            target, count = build_package(root, Path(directory) / "transfer.zip")
            with zipfile.ZipFile(target) as archive:
                names = archive.namelist()
                self.assertIn("rehab_guard/main.py", names)
                self.assertIn("rehab_guard/models/pose.task", names)
                self.assertFalse(any(".venv" in n or "outputs/" in n or "__pycache__" in n or "unknown_secret" in n for n in names))
                self.assertIsNone(archive.testzip())
            self.assertEqual(count, 4)


if __name__ == "__main__":
    unittest.main()
