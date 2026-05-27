"""测试运行器 - 命令行入口"""

import sys
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent


def main():
    """命令行运行测试"""
    args = sys.argv[1:]

    if not args:
        # 默认运行冒烟测试
        args = ["-m", "smoke", "-v"]

    cmd = [
        sys.executable, "-m", "pytest",
        *args,
        f"--rootdir={PROJECT_ROOT}",
    ]
    print(f"运行: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=PROJECT_ROOT)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
