"""创建源码迁移ZIP：包含本地已有模型与说明，排除本机环境、缓存和个人输出。"""

from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DIRECTORIES = ("src", "tools", "tests", "config", "models", "docs", "scripts", "examples")
ROOT_FILES = (".gitignore", "README.md", "PRIVACY.md", "THIRD_PARTY_NOTICES.md", "main.py", "start_pi.py", "requirements.txt",
              "requirements-lock.txt", "setup.bat", "start_app.bat", "start_app_demo.bat")


def package_files(root=ROOT):
    """仅打包明确列出的项目目录，不跟随符号链接，不包含输出或任何虚拟环境。"""
    root = Path(root).resolve()
    files = []
    for name in ROOT_FILES:
        path = root / name
        if path.is_file() and not path.is_symlink():
            files.append(path)
    for directory in DIRECTORIES:
        for path in (root / directory).rglob("*"):
            relative = path.relative_to(root)
            if (path.is_file() and not path.is_symlink()
                    and "__pycache__" not in relative.parts and path.suffix not in (".pyc", ".pyo")
                    and root in path.resolve().parents):
                files.append(path)
    return sorted(files)


def build_package(root=ROOT, target=None):
    root = Path(root).resolve()
    target = Path(target) if target else root.parent / "rehab_guard_transfer.zip"
    files = package_files(root)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, (Path("rehab_guard") / path.relative_to(root)).as_posix())
    return target, len(files)


if __name__ == "__main__":
    target, count = build_package()
    print(f"迁移包：{target}\n文件：{count}个；大小：{target.stat().st_size / 1024 / 1024:.2f}MB")
    print("不包含.venv和outputs。目标电脑安装Python 3.12 x64后运行setup.bat。")
