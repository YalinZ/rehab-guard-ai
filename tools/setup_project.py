"""Windows新电脑初始化：重建本机环境，按已验证版本安装，再做模型自检。

不自动删除旧虚拟环境、不覆盖已验证依赖锁、不接触训练报告。
"""

import argparse
from pathlib import Path
import platform
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run(command, capture=False):
    """参数列表传递给子进程，避免路径空格或中文引起命令拼接问题。"""
    result = subprocess.run(command, cwd=ROOT, check=True,
                            stdout=subprocess.PIPE if capture else None,
                            encoding="utf-8" if capture else None,
                            errors="replace" if capture else None)
    return result.stdout if capture else None


def main():
    parser = argparse.ArgumentParser(description="Windows x64 / Python 3.12 项目初始化")
    parser.add_argument("--check-only", action="store_true", help="检查现有环境，不联网安装")
    parser.add_argument("--index-url", help="可选PyPI镜像地址，仅用于本次安装")
    args = parser.parse_args()
    if platform.system() != "Windows" or struct.calcsize("P") != 8 or sys.version_info[:2] != (3, 12):
        raise RuntimeError("此安装入口要求Windows、64位Python 3.12。开发板配置思路见docs/DEPLOYMENT.md。")
    if platform.machine().lower() not in ("amd64", "x86_64"):
        raise RuntimeError("当前锁定环境只验证Windows x64；ARM设备请单独适配。")
    interpreter = ROOT / ".venv" / "Scripts" / "python.exe"
    if not interpreter.is_file():
        if args.check_only:
            raise RuntimeError("未找到项目环境。请先运行setup.bat。")
        print("创建项目独立环境……", flush=True)
        run([sys.executable, "-m", "venv", str(ROOT / ".venv")])
    # 旧电脑复制来的.venv即使文件存在也可能无法启动；失败时保留供人工排查。
    run([str(interpreter), "-X", "utf8", "-c",
         "import sys,struct; assert sys.version_info[:2]==(3,12) and struct.calcsize('P')==8, '需要64位Python3.12'"])
    if not args.check_only:
        command = [str(interpreter), "-m", "pip", "install", "-r", str(ROOT / "requirements-lock.txt")]
        if args.index_url:
            command += ["--index-url", args.index_url]
        run(command)
        run([str(interpreter), "-X", "utf8", "-m", "tools.download_pose_model"])
    run([str(interpreter), "-m", "pip", "check"])
    run([str(interpreter), "-X", "utf8", "-m", "tools.pose_preview", "--self-test"])
    installed = run([str(interpreter), "-m", "pip", "freeze"], capture=True)
    (ROOT / "outputs").mkdir(exist_ok=True)
    (ROOT / "outputs" / "environment-installed.txt").write_text(installed, encoding="utf-8")
    print("环境检查完成。双击start_app.bat启动。", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.CalledProcessError, OSError) as error:
        print(f"初始化失败：{error}\n不要复制旧.venv；请查看docs/DEPLOYMENT.md。", file=sys.stderr)
        sys.exit(1)
