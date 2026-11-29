"""桌面版一键构建脚本。

流程：前端构建 → 复制 dist 到 backend/frontend_dist → 生成图标 → PyInstaller 打包
产物：backend/dist/极客矩阵/（整目录拷贝即可分发，双击 极客矩阵.exe 运行）

用法：python build_desktop.py [--skip-frontend]
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
BACKEND = Path(__file__).resolve().parent
DIST_FRONTEND = BACKEND / "frontend_dist"


def run(cmd: list[str], cwd: Path | None = None) -> None:
    # Windows 下 npm 等是 .cmd，需解析全路径供 CreateProcess 使用
    resolved = shutil.which(cmd[0]) or cmd[0]
    print(f"$ {' '.join([resolved, *cmd[1:]])}  (cwd={cwd or Path.cwd()})")
    result = subprocess.run([resolved, *cmd[1:]], cwd=cwd)
    if result.returncode != 0:
        sys.exit(f"命令失败：{' '.join(cmd)}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-frontend", action="store_true", help="复用已有前端构建产物")
    args = parser.parse_args()

    if not args.skip_frontend:
        run(["npm", "run", "build"], cwd=FRONTEND)
    if DIST_FRONTEND.exists():
        shutil.rmtree(DIST_FRONTEND)
    shutil.copytree(FRONTEND / "dist", DIST_FRONTEND)
    print(f"[OK] 前端产物 → {DIST_FRONTEND}")

    # 桌面图标（缺失时用扩展图标转 ico）
    icon = BACKEND / "desktop-icon.ico"
    if not icon.exists():
        src = ROOT / "extension" / "icon.png"
        if src.exists():
            from PIL import Image

            Image.open(src).save(icon, format="ICO", sizes=[(32, 32), (64, 64), (128, 128)])
            print("[OK] 已生成 desktop-icon.ico")

    run(
        [str(BACKEND / ".venv" / "Scripts" / "pyinstaller.exe"), "desktop.spec", "--noconfirm"],
        cwd=BACKEND,
    )

    out = BACKEND / "dist" / "极客矩阵"
    print(
        "==================== 构建完成 ====================\n"
        f"产物目录：{out}\n"
        "  双击 极客矩阵.exe 即可运行（数据保存在该目录 data/ 下）\n"
        "  冒烟验证：.\\极客矩阵.exe --smoke-test\n"
        "    成功后查看同目录 desktop-smoke-result.txt（内容 DESKTOP_SMOKE_OK port=xxxx）\n"
        "=================================================="
    )


if __name__ == "__main__":
    main()
