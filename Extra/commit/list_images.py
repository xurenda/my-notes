#!/usr/bin/env python3
"""列出笔记库图片，以及缺少含义的文件名。

在笔记库根目录运行：
    python3 Extra/commit/list_images.py
    python3 Extra/commit/list_images.py --path "某个文件夹" --needs-name
    python3 Extra/commit/list_images.py --changed --needs-name

只读，不修改文件。
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from image_common import (
    is_image_file,
    is_meaningless_name,
    iter_images,
    rel_to_vault,
    require_python,
    should_skip_file,
    vault_root_from_script,
)

SKIP_NOTE_DIRS = {".git", ".obsidian", ".trash", "node_modules"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="列出图片及其引用位置。")
    parser.add_argument("--vault", type=Path, default=None, help="笔记库根目录，默认按脚本位置推断")
    parser.add_argument("--path", type=Path, default=None, help="只列出该文件或文件夹")
    parser.add_argument("--changed", action="store_true", help="只列出 git 中改动过的图片")
    parser.add_argument("--needs-name", action="store_true", help="只列出缺少含义的文件名")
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


def iter_notes(vault: Path):
    for path in sorted(vault.rglob("*.md")):
        if any(part in SKIP_NOTE_DIRS for part in path.parts):
            continue
        rel = path.relative_to(vault)
        if rel.parts[:2] == ("Extra", "commit"):
            continue
        yield path


def notes_referencing(vault: Path, image: Path) -> list[str]:
    hits: list[str] = []
    name = re.escape(image.name)
    pattern = re.compile(
        rf"(?:!?\[\[(?:[^\]|#]*/)?{name}(?:\|[^\]]*)?\]\]|!\[[^\]]*\]\((?:[^)]*/)?{name}(?:\s[^)]*)?\))"
    )
    for note in iter_notes(vault):
        try:
            text = note.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if pattern.search(text):
            hits.append(rel_to_vault(note, vault))
    return hits


def main() -> int:
    require_python()
    args = parse_args()
    vault = (args.vault or vault_root_from_script()).resolve()
    scope = resolve_scope(vault, args.path)

    if args.changed:
        files = git_changed_images(vault)
        if scope is not None:
            files = [path for path in files if path == scope or scope in path.parents]
    else:
        files = list(iter_images(vault, scope))

    if args.needs_name:
        files = [path for path in files if is_meaningless_name(path.name)]

    print(f"笔记库：{vault}")
    print(f"图片数量：{len(files)}")
    print()
    for path in files:
        rel = rel_to_vault(path, vault)
        flag = "缺少含义" if is_meaningless_name(path.name) else "可保留名称"
        refs = notes_referencing(vault, path)
        print(rel)
        print(f"  名称：{flag}")
        if refs:
            print(f"  引用：{', '.join(refs)}")
        else:
            print("  引用：未在 md 中找到文件名")
        print()
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
