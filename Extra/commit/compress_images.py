#!/usr/bin/env python3
"""把笔记库图片转成 WebP，并在宽或高超过 2160 时缩小。

在笔记库根目录运行：
    python3 Extra/commit/compress_images.py
    python3 Extra/commit/compress_images.py --path "某个文件夹"
    python3 Extra/commit/compress_images.py --changed --apply --map-out /tmp/notes-image-compress.json

默认只预览。加上 --apply 才会改原文件。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from io import BytesIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from image_common import (
    MAX_EDGE,
    WEBP_QUALITY,
    is_image_file,
    rel_to_vault,
    require_pillow,
    require_python,
    should_skip_file,
    vault_root_from_script,
    iter_images,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="预览或执行图片压缩，输出为 WebP。")
    parser.add_argument("--vault", type=Path, default=None, help="笔记库根目录，默认按脚本位置推断")
    parser.add_argument("--path", type=Path, default=None, help="只处理该文件或文件夹，相对路径相对于笔记库根目录")
    parser.add_argument("--changed", action="store_true", help="只处理 git 中新增、修改、重命名和未跟踪的图片")
    parser.add_argument("--apply", action="store_true", help="真正改写文件。默认只预览")
    parser.add_argument("--map-out", type=Path, default=None, help="把旧路径到新路径的映射写成 JSON")
    return parser.parse_args()


def resolve_scope(vault: Path, raw: Path | None) -> Path | None:
    if raw is None:
        return None
    scope = raw if raw.is_absolute() else vault / raw
    if not scope.exists():
        raise SystemExit(f"找不到路径：{scope}")
    return scope


def git_changed_images(vault: Path) -> list[Path]:
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain", "-z", "-uall"],
            cwd=vault,
            check=True,
            capture_output=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        raise SystemExit(f"无法读取 git 状态：{exc}") from exc
    entries = result.stdout.split(b"\0")
    paths: list[Path] = []
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if not entry:
            continue
        text = entry.decode("utf-8", errors="surrogateescape")
        status = text[:2]
        name = text[3:]
        if status[0] in {"R", "C"} or status[1] in {"R", "C"}:
            if i < len(entries) and entries[i]:
                name = entries[i].decode("utf-8", errors="surrogateescape")
                i += 1
        path = vault / name
        if path.is_file() and is_image_file(path) and not should_skip_file(path, vault):
            paths.append(path)
    return sorted(set(paths))


def target_size(width: int, height: int) -> tuple[int, int, bool]:
    longest = max(width, height)
    if longest <= MAX_EDGE:
        return width, height, False
    scale = MAX_EDGE / longest
    return max(1, round(width * scale)), max(1, round(height * scale)), True


def image_has_transparency(image) -> bool:
    if "A" in image.getbands() or image.mode in {"LA", "PA", "RGBA"}:
        return True
    return "transparency" in image.info


def encode_original(path: Path, image) -> bytes | None:
    """在原格式上再压一次。PNG 和 BMP 无损，JPEG 按质量 90 重编码。"""
    suffix = path.suffix.lower()
    buf = BytesIO()
    if suffix == ".png":
        image.save(buf, format="PNG", optimize=True, compress_level=9)
    elif suffix in {".jpg", ".jpeg"}:
        converted = image
        if converted.mode not in {"RGB", "L"}:
            converted = converted.convert("RGB")
        converted.save(buf, format="JPEG", quality=WEBP_QUALITY, optimize=True)
    elif suffix == ".bmp":
        image.save(buf, format="BMP")
    else:
        return None
    return buf.getvalue()


def encode_webp(image, dest_size: tuple[int, int]) -> bytes:
    Image = require_pillow()
    converted = image
    if converted.mode not in {"RGB", "RGBA"}:
        converted = converted.convert("RGBA" if image_has_transparency(converted) else "RGB")
    if converted.size != dest_size:
        converted = converted.resize(dest_size, Image.Resampling.LANCZOS)
    buf = BytesIO()
    converted.save(buf, format="WEBP", quality=WEBP_QUALITY, method=6)
    return buf.getvalue()


def plan_one(path: Path, vault: Path) -> dict[str, object]:
    Image = require_pillow()
    rel = rel_to_vault(path, vault)
    original_size = path.stat().st_size
    try:
        with Image.open(path) as image:
            image.load()
            width, height = image.size
            animated = bool(getattr(image, "is_animated", False) or getattr(image, "n_frames", 1) > 1)
            if animated:
                return {
                    "src": rel,
                    "dest": rel,
                    "width": width,
                    "height": height,
                    "new_width": width,
                    "new_height": height,
                    "old_bytes": original_size,
                    "new_bytes": original_size,
                    "resized": False,
                    "keep_original": True,
                    "reason": "animated",
                    "encoded": b"",
                    "path": path,
                    "dest_path": path,
                    "error": None,
                }
            new_width, new_height, resized = target_size(width, height)
            dest = path.with_suffix(".webp")
            dest_rel = rel_to_vault(dest, vault)
            already_webp = path.suffix.lower() == ".webp"
            encoded = encode_webp(image, (new_width, new_height))
            original_encoded = None
            if (not already_webp) and (not resized) and len(encoded) >= original_size:
                original_encoded = encode_original(path, image)
    except Exception as exc:  # noqa: BLE001
        return {
            "src": rel,
            "dest": rel,
            "width": 0,
            "height": 0,
            "new_width": 0,
            "new_height": 0,
            "old_bytes": original_size,
            "new_bytes": original_size,
            "resized": False,
            "keep_original": True,
            "reason": "unreadable",
            "encoded": b"",
            "path": path,
            "dest_path": path,
            "error": str(exc),
        }

    keep_original = False
    reason = "convert"
    if already_webp and not resized and len(encoded) >= original_size:
        keep_original = True
        reason = "already-webp"
    elif (not already_webp) and (not resized) and len(encoded) >= original_size:
        keep_original = True
        reason = "webp-not-smaller"
        if original_encoded is not None and len(original_encoded) < original_size:
            keep_original = False
            reason = "original-compressed"
            encoded = original_encoded
            dest = path
            dest_rel = rel

    if dest.exists() and dest.resolve() != path.resolve():
        return {
            "src": rel,
            "dest": rel,
            "width": width,
            "height": height,
            "new_width": width,
            "new_height": height,
            "old_bytes": original_size,
            "new_bytes": original_size,
            "resized": False,
            "keep_original": True,
            "reason": "dest-exists",
            "encoded": b"",
            "path": path,
            "dest_path": path,
            "error": f"目标文件已存在：{dest_rel}",
        }

    return {
        "src": rel,
        "dest": rel if keep_original else dest_rel,
        "width": width,
        "height": height,
        "new_width": width if keep_original else new_width,
        "new_height": height if keep_original else new_height,
        "old_bytes": original_size,
        "new_bytes": original_size if keep_original else len(encoded),
        "resized": resized and not keep_original,
        "keep_original": keep_original,
        "reason": reason,
        "encoded": encoded,
        "path": path,
        "dest_path": path if keep_original else dest,
        "error": None,
    }


def apply_plan(item: dict[str, object]) -> None:
    if item["keep_original"]:
        return
    dest: Path = item["dest_path"]  # type: ignore[assignment]
    src: Path = item["path"]  # type: ignore[assignment]
    dest.write_bytes(item["encoded"])  # type: ignore[arg-type]
    if src.resolve() != dest.resolve():
        src.unlink()


def format_kb(num: int) -> str:
    return f"{num / 1024:.1f} KB"


def main() -> int:
    require_python()
    require_pillow()
    args = parse_args()
    vault = (args.vault or vault_root_from_script()).resolve()
    scope = resolve_scope(vault, args.path)

    if args.changed:
        files = git_changed_images(vault)
        if scope is not None:
            files = [path for path in files if path == scope or scope in path.parents]
    else:
        files = list(iter_images(vault, scope))

    print(f"笔记库：{vault}")
    print("模式：真正改写文件" if args.apply else "模式：预览，不改文件")
    print(f"待检查图片：{len(files)}")
    print()

    mapping: dict[str, str] = {}
    changed = 0
    skipped = 0
    errors = 0
    old_total = 0
    new_total = 0

    if not files and scope is not None and scope.is_file() and scope.suffix.lower() == ".gif":
        print(f"跳过动画文件：{rel_to_vault(scope, vault)}")

    for path in files:
        item = plan_one(path, vault)
        old_total += int(item["old_bytes"])
        new_total += int(item["new_bytes"])
        if item["keep_original"]:
            action = "保持"
        elif item["reason"] == "original-compressed":
            action = "原格式压缩"
        else:
            action = "转换"
        extra = f"  {item['error']}" if item.get("error") else ""
        print(
            f"{action}  {item['src']}  {item['width']}x{item['height']} {format_kb(int(item['old_bytes']))}"
            f"  ->  {item['dest']}  {item['new_width']}x{item['new_height']} {format_kb(int(item['new_bytes']))}"
            f"  [{item['reason']}]{extra}"
        )
        if item.get("error"):
            errors += 1
        if item["keep_original"]:
            skipped += 1
            continue
        changed += 1
        if item["src"] != item["dest"]:
            mapping[str(item["src"])] = str(item["dest"])
        if args.apply:
            apply_plan(item)

    if args.map_out:
        args.map_out.write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print()
        print(f"映射已写入：{args.map_out}")

    print()
    print(f"将转换或已转换：{changed}")
    print(f"保持原文件：{skipped}")
    print(f"体积：{format_kb(old_total)} -> {format_kb(new_total)}")
    if not args.apply:
        print("这是预览。确认后加上 --apply 才会改原文件。")
    if errors:
        print(f"有 {errors} 个文件无法处理，已跳过。")
        return 1
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
