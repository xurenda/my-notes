#!/usr/bin/env python3
"""图片脚本共用的路径、依赖检查和文件名判断。"""

from __future__ import annotations

import re
import sys
from pathlib import Path

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}
SKIP_EXTS = {".gif"}
SKIP_DIR_NAMES = {".git", ".obsidian", ".trash", "node_modules", "__pycache__"}
SKIP_PREFIXES = (
    ("Extra", "fonts"),
    ("Extra", "commit"),
    ("Extra", "Excalidraw"),
    ("Extra", "Template"),
)
MAX_EDGE = 2160
WEBP_QUALITY = 90
MEANINGLESS_NAME_RE = re.compile(
    r"""
    ^(
        pasted[\s_-]*image\b.*
        | image[\s_-]*\d.*
        | img[\s_-]*\d+
        | screenshot\b.*
        | 截屏.*
        | 截图.*
        | 微信图片.*
        | \d+
    )$
    """,
    re.IGNORECASE | re.VERBOSE,
)
UNSAFE_NAME_RE = re.compile(r'[\\/:*?"<>|]')


def vault_root_from_script() -> Path:
    return Path(__file__).resolve().parents[2]


def rel_to_vault(path: Path, vault: Path) -> str:
    return path.resolve().relative_to(vault.resolve()).as_posix()


def should_skip_dir(path: Path, vault: Path) -> bool:
    try:
        rel = path.resolve().relative_to(vault.resolve())
    except ValueError:
        return True
    if any(part in SKIP_DIR_NAMES for part in rel.parts):
        return True
    return any(rel.parts[: len(prefix)] == prefix for prefix in SKIP_PREFIXES)


def should_skip_file(path: Path, vault: Path) -> bool:
    if should_skip_dir(path.parent, vault):
        return True
    return path.suffix.lower() in SKIP_EXTS or path.suffix.lower() not in IMAGE_EXTS | SKIP_EXTS


def is_image_file(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_EXTS


def is_meaningless_name(filename: str) -> bool:
    stem = Path(filename).stem.strip()
    return bool(MEANINGLESS_NAME_RE.match(stem))


def is_safe_webp_name(filename: str) -> bool:
    path = Path(filename)
    if path.suffix.lower() != ".webp":
        return False
    if not path.stem.strip() or UNSAFE_NAME_RE.search(path.stem):
        return False
    return True


def require_python() -> None:
    if sys.version_info < (3, 9):
        raise SystemExit("当前 python3 版本过低，需要 Python 3.9 或更高版本。请安装后重试。")


def require_pillow():
    try:
        from PIL import Image
    except ImportError as exc:
        raise SystemExit(
            "缺少 Pillow，无法处理图片。请先安装 Pillow，并确保当前 python3 能 import PIL。\n"
            "Homebrew Python 若提示 externally managed，可按 pip 说明安装，例如：\n"
            "python3 -m pip install --user --break-system-packages Pillow\n"
            "安装完成后重新运行。在此之前不要继续压缩或改图。"
        ) from exc
    try:
        from io import BytesIO

        buf = BytesIO()
        Image.new("RGB", (1, 1)).save(buf, format="WEBP", quality=WEBP_QUALITY)
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(
            "当前 Pillow 不能读写 WebP。请重新安装带 WebP 支持的 Pillow："
            "python3 -m pip install --upgrade Pillow\n"
            "安装完成后重新运行。在此之前不要继续压缩或改图。"
        ) from exc
    return Image


def iter_images(vault: Path, scope: Path | None = None):
    root = (scope or vault).resolve()
    if root.is_file():
        if is_image_file(root) and not should_skip_file(root, vault):
            yield root
        return
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if should_skip_file(path, vault):
            continue
        if is_image_file(path):
            yield path
