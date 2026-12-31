#!/usr/bin/env python3
"""检查笔记库里的 permalink 和 tags。

在笔记库根目录运行：
    python3 Extra/commit/check_frontmatter.py

只读，不修改任何文件。有问题时退出码为 1。
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

PERMALINK_RE = re.compile(r"^[a-z]+(?:-[a-z]+)*$")
SKIP_DIRS = {".git", ".obsidian", "node_modules"}


def vault_root_from_script() -> Path:
    return Path(__file__).resolve().parents[2]



def unquoted_yaml_problem(value: str) -> str | None:
    """Return a reason if an unquoted scalar is likely to break YAML."""
    if not value:
        return None
    if value[0] in {'"', "'"}:
        return None
    if value[0] in {"|", ">"}:
        return None
    if value.startswith("@"):
        return "未加引号的值以 @ 开头"
    if ": " in value:
        return "未加引号的值里有英文冒号加空格"
    return None


def scan_yaml_risks(text: str) -> list[tuple[str, str]]:
    if not text.startswith("---"):
        return []
    end = text.find("\n---", 3)
    if end < 0:
        return []
    risks: list[tuple[str, str]] = []
    for line in text[3:end].splitlines():
        stripped = line.lstrip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- "):
            reason = unquoted_yaml_problem(stripped[2:].strip())
            if reason:
                risks.append(("列表项", reason))
            continue
        if line[:1].isspace():
            continue
        match = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if not match:
            continue
        reason = unquoted_yaml_problem(match.group(2).strip())
        if reason:
            risks.append((match.group(1), reason))
    return risks


def parse_frontmatter(text: str) -> dict[str, object] | None:
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end < 0:
        return None
    lines = text[3:end].splitlines()
    data: dict[str, object] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        match = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if not match:
            i += 1
            continue
        key, rest = match.group(1), match.group(2).strip()
        if key in {"tags", "aliases"}:
            values: list[str] = []
            if rest.startswith("[") and rest.endswith("]"):
                inner = rest[1:-1].strip()
                if inner:
                    values = [part.strip().strip("\"'") for part in inner.split(",") if part.strip()]
            elif rest:
                values = [rest.strip("\"'")]
            else:
                j = i + 1
                while j < len(lines) and re.match(r"^\s*-\s+", lines[j]):
                    values.append(re.sub(r"^\s*-\s+", "", lines[j]).strip().strip("\"'"))
                    j += 1
                i = j - 1
            data[key] = values
        else:
            data[key] = rest.strip("\"'")
        i += 1
    return data


def load_tag_list(path: Path) -> list[str]:
    if not path.exists():
        raise SystemExit(f"找不到 tag 列表：{path}")
    tags: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^\s*-\s+(.+?)\s*$", line)
        if match:
            tags.append(match.group(1).strip().strip("\"'"))
    return tags


def iter_notes(vault: Path):
    for path in sorted(vault.rglob("*.md")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.name.endswith(".excalidraw.md"):
            continue
        rel = path.relative_to(vault)
        if rel.parts and rel.parts[0] == "Extra":
            continue
        yield path


def main() -> int:
    parser = argparse.ArgumentParser(description="检查 permalink 是否合法且唯一，以及 tags 是否在列表中。")
    parser.add_argument("--vault", type=Path, default=None, help="笔记库根目录，默认按脚本位置推断")
    args = parser.parse_args()
    vault = (args.vault or vault_root_from_script()).resolve()
    tag_file = vault / "Extra" / "commit" / "tags.md"
    allowed = load_tag_list(tag_file)
    allowed_set = set(allowed)

    permalinks: dict[str, list[str]] = defaultdict(list)
    invalid: list[tuple[str, str]] = []
    unknown_tags: list[tuple[str, str]] = []
    used_tags: dict[str, list[str]] = defaultdict(list)
    missing_permalink: list[str] = []
    yaml_risks: list[tuple[str, str, str]] = []
    note_count = 0

    for path in iter_notes(vault):
        note_count += 1
        rel = str(path.relative_to(vault))
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            print(f"无法按 UTF-8 读取：{rel}")
            continue
        for key, reason in scan_yaml_risks(text):
            yaml_risks.append((rel, key, reason))
        fm = parse_frontmatter(text)
        if not fm:
            continue
        permalink = fm.get("permalink")
        if isinstance(permalink, str) and permalink:
            permalinks[permalink].append(rel)
            if not PERMALINK_RE.fullmatch(permalink):
                invalid.append((rel, permalink))
        tags = fm.get("tags") or []
        if isinstance(tags, list):
            for tag in tags:
                if not tag:
                    continue
                used_tags[tag].append(rel)
                if tag not in allowed_set:
                    unknown_tags.append((rel, tag))

    problems = 0
    print(f"笔记库：{vault}")
    print(f"检查的普通 md：{note_count}")
    print(f"tag 列表：{tag_file.relative_to(vault)}（{len(allowed)} 个）")
    print()

    print("已有 permalink：")
    if not permalinks:
        print("  （无）")
    else:
        for value in sorted(permalinks):
            files = permalinks[value]
            print(f"  {value}  <-  {', '.join(files)}")
    print()

    duplicates = {k: v for k, v in permalinks.items() if len(v) > 1}
    print("重复的 permalink：")
    if not duplicates:
        print("  （无）")
    else:
        problems += len(duplicates)
        for value, files in sorted(duplicates.items()):
            print(f"  {value}")
            for rel in files:
                print(f"    {rel}")
    print()

    print("格式不合法的 permalink（只允许小写英文字母和短横线，且不能以短横线开头、结尾或连续出现）：")
    if not invalid:
        print("  （无）")
    else:
        problems += len(invalid)
        for rel, value in invalid:
            print(f"  {rel}: {value}")
    print()

    print("不在 tag 列表中的 tags：")
    if not unknown_tags:
        print("  （无）")
    else:
        problems += len(unknown_tags)
        for rel, tag in unknown_tags:
            print(f"  {rel}: {tag}")
    print()

    print("可能无法被 YAML 解析的 frontmatter：")
    if not yaml_risks:
        print("  （无）")
    else:
        problems += len(yaml_risks)
        for rel, key, reason in yaml_risks:
            print(f"  {rel}: {key}，{reason}")
    print()

    unused = [tag for tag in allowed if tag not in used_tags]
    print("列表中尚未被普通笔记使用的 tags：")
    if not unused:
        print("  （无）")
    else:
        for tag in unused:
            print(f"  {tag}")
    print()

    if problems:
        print(f"发现 {problems} 处需要处理的问题。")
        return 1
    print("没有发现重复或非法的 permalink，也没有列表之外的 tag，也没有明显无法解析的 frontmatter。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
