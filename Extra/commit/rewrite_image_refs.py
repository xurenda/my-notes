#!/usr/bin/env python3
"""按映射更新笔记中的图片引用，必要时同时改文件名。

在笔记库根目录运行：
    python3 Extra/commit/rewrite_image_refs.py --map /tmp/notes-image-compress.json
    python3 Extra/commit/rewrite_image_refs.py --map /tmp/notes-image-rename.json --rename-files --apply

默认只预览。加上 --apply 才会改文件。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote, unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))

from image_common import (
    is_safe_webp_name,
    rel_to_vault,
    require_python,
    vault_root_from_script,
)

SKIP_NOTE_DIRS = {".git", ".obsidian", ".trash", "node_modules"}
IMAGE_EXT_RE = r"(?:png|jpe?g|bmp|webp|gif)"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="按映射更新图片引用，并可同时重命名图片文件。")
    parser.add_argument("--vault", type=Path, default=None, help="笔记库根目录，默认按脚本位置推断")
    parser.add_argument("--map", type=Path, required=True, help="旧路径到新路径的 JSON 映射")
    parser.add_argument("--rename-files", action="store_true", help="同时按映射重命名图片文件")
    parser.add_argument("--apply", action="store_true", help="真正改写文件。默认只预览")
    return parser.parse_args()


def load_mapping(path: Path, vault: Path) -> dict[str, str]:
    if not path.exists():
        raise SystemExit(f"找不到映射文件：{path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit("映射文件必须是 JSON 对象，键和值都是相对笔记库根目录的路径。")
    if not data:
        return {}
    mapping: dict[str, str] = {}
    dests: dict[str, str] = {}
    for raw_src, raw_dest in data.items():
        if not isinstance(raw_src, str) or not isinstance(raw_dest, str):
            raise SystemExit("映射的键和值都必须是字符串路径。")
        src = Path(raw_src).as_posix().lstrip("./")
        dest = Path(raw_dest).as_posix().lstrip("./")
        dest_name = Path(dest).name
        if Path(dest).suffix.lower() == ".webp" and not is_safe_webp_name(dest_name):
            raise SystemExit(f"新文件名不安全或不是 .webp：{dest}")
        if dest in dests and dests[dest] != src:
            raise SystemExit(f"多个旧文件映射到同一个新路径：{dest}")
        dests[dest] = src
        mapping[src] = dest
        src_path = vault / src
        dest_path = vault / dest
        if src_path.exists() and dest_path.exists() and src_path.resolve() != dest_path.resolve():
            raise SystemExit(f"目标文件已存在：{dest}")
    return mapping


def iter_notes(vault: Path):
    for path in sorted(vault.rglob("*.md")):
        if any(part in SKIP_NOTE_DIRS for part in path.parts):
            continue
        rel = path.relative_to(vault)
        if rel.parts[:2] == ("Extra", "commit"):
            continue
        yield path


def replacement_pairs(mapping: dict[str, str]) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    basename_targets: dict[str, set[str]] = {}
    for src, dest in mapping.items():
        basename_targets.setdefault(Path(src).name, set()).add(Path(dest).name)

    def add(old: str, new: str) -> None:
        item = (old, new)
        if old and old != new and item not in seen:
            seen.add(item)
            pairs.append(item)

    for src, dest in mapping.items():
        add(src, dest)
        add(quote(src), quote(dest))
        src_name = Path(src).name
        dest_name = Path(dest).name
        if len(basename_targets[src_name]) == 1:
            add(src_name, dest_name)
            add(quote(src_name), quote(dest_name))
            add(src_name.replace(" ", "%20"), dest_name.replace(" ", "%20"))
    pairs.sort(key=lambda item: len(item[0]), reverse=True)
    return pairs


def split_code_regions(text: str) -> list[tuple[bool, str]]:
    """Split markdown into code and non-code regions. Code regions are not rewritten."""
    lines = text.splitlines(keepends=True)
    segments: list[tuple[bool, str]] = []
    buf: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0

    def flush(protected: bool) -> None:
        if buf:
            segments.append((protected, "".join(buf)))
            buf.clear()

    for line in lines:
        stripped = line.lstrip(" ")
        indent = len(line) - len(stripped)
        marker = None
        if indent <= 3:
            if stripped.startswith("```"):
                marker = "`"
            elif stripped.startswith("~~~"):
                marker = "~"
        if marker:
            run = len(stripped) - len(stripped.lstrip(marker))
            if not in_fence:
                flush(False)
                in_fence = True
                fence_char = marker
                fence_len = run
                buf.append(line)
                continue
            rest = stripped[run:]
            if marker == fence_char and run >= fence_len and rest.strip() == "":
                buf.append(line)
                flush(True)
                in_fence = False
                fence_char = ""
                fence_len = 0
                continue
        buf.append(line)
    flush(in_fence)
    return segments


def protect_inline_code(text: str) -> tuple[str, list[str]]:
    saved: list[str] = []

    def keep(match: re.Match[str]) -> str:
        saved.append(match.group(0))
        return f"\x00INLINE{len(saved) - 1}\x00"

    return re.sub(r"(`+)(?:\\.|(?!\1).)*?\1", keep, text), saved


def restore_inline_code(text: str, saved: list[str]) -> str:
    for index, value in enumerate(saved):
        text = text.replace(f"\x00INLINE{index}\x00", value)
    return text


def replace_in_text(text: str, pairs: list[tuple[str, str]]) -> tuple[str, int]:
    count = 0

    def replace_one(value: str, old: str, new: str) -> str | None:
        if value == old:
            return new
        for sep in ("/", "\\"):
            suffix = sep + old
            if value.endswith(suffix):
                return value[: -len(old)] + new
        return None

    def replace_target(target: str) -> str:
        nonlocal count
        candidates = [target]
        decoded = unquote(target)
        if decoded != target:
            candidates.append(decoded)
        for value in candidates:
            for old, new in pairs:
                replaced = replace_one(value, old, new)
                if replaced is not None:
                    count += 1
                    return replaced
        return target

    def wiki_sub(match: re.Match[str]) -> str:
        inner = match.group(1)
        target, *rest = inner.split("|", 1)
        new_target = replace_target(target)
        rebuilt = new_target if not rest else f"{new_target}|{rest[0]}"
        bangs = "!" if match.group(0).startswith("!") else ""
        return f"{bangs}[[{rebuilt}]]"

    def md_sub(match: re.Match[str]) -> str:
        alt = match.group(1)
        target = match.group(2)
        return f"![{alt}]({replace_target(target)})"

    pieces: list[str] = []
    for protected, segment in split_code_regions(text):
        if protected:
            pieces.append(segment)
            continue
        segment, saved = protect_inline_code(segment)
        segment = re.sub(r"!?\[\[([^\]]+)\]\]", wiki_sub, segment)
        segment = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", md_sub, segment)
        pieces.append(restore_inline_code(segment, saved))
    return "".join(pieces), count


def rename_files(vault: Path, mapping: dict[str, str], apply: bool) -> None:
    for src, dest in mapping.items():
        src_path = vault / src
        dest_path = vault / dest
        if not src_path.exists():
            print(f"跳过，找不到旧文件：{src}")
            continue
        print(f"重命名  {src}  ->  {dest}")
        if apply:
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            src_path.rename(dest_path)


def main() -> int:
    require_python()
    args = parse_args()
    vault = (args.vault or vault_root_from_script()).resolve()
    mapping = load_mapping(args.map, vault)
    pairs = replacement_pairs(mapping)

    print(f"笔记库：{vault}")
    print("模式：真正改写文件" if args.apply else "模式：预览，不改文件")
    print(f"映射条数：{len(mapping)}")
    print()
    if not mapping:
        print("映射为空，没有需要更新的引用。")
        return 0

    if args.rename_files:
        rename_files(vault, mapping, args.apply)
        print()

    changed_notes = 0
    for note in iter_notes(vault):
        original = note.read_text(encoding="utf-8")
        updated, count = replace_in_text(original, pairs)
        if updated == original:
            continue
        changed_notes += 1
        print(f"更新引用  {rel_to_vault(note, vault)}  ({count} 处链接)")
        if args.apply:
            note.write_text(updated, encoding="utf-8")

    print()
    print(f"将更新或已更新的笔记：{changed_notes}")
    if not args.apply:
        print("这是预览。确认后加上 --apply 才会改文件。")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
