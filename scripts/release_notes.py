#!/usr/bin/env python3
"""Print Markdown for the release at HEAD. Use a full checkout with tags."""

import argparse
import html
import re
import subprocess
import sys


VERSION = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+-private")
# Accept both Conventional Commits and the imperative subjects used in this repo.
CATEGORIES = {
    "新增功能": {"feat", "add", "enable", "introduce", "support"},
    "问题修复": {"fix", "fixes", "correct", "prevent", "restore", "revert", "guard"},
    "性能与重构": {"perf", "refactor", "optimize", "separate", "simplify"},
    "文档与翻译": {"docs", "i18n", "l10n", "translate", "document"},
    "构建与测试": {"build", "ci", "test", "tests", "chore", "deps"},
}


def git(*args):
    return subprocess.check_output(["git", *args]).decode("utf-8", errors="replace")


def previous_tag(current):
    tags = git("tag", "--list", "--merged", "HEAD", "v*").splitlines()
    matches = [f"--match={tag}" for tag in tags if tag != current and VERSION.fullmatch(tag)]
    if not matches:
        return None
    # Exact tag patterns exclude lookalikes such as v1.2.3-private-test.
    return git("describe", "--tags", "--abbrev=0", *matches, "HEAD").strip()


def category(subject):
    prefix = re.match(r"([a-zA-Z][a-zA-Z0-9]*)(?:\([^)]*\))?(!)?:\s+", subject)
    if prefix and prefix[2]:
        return "不兼容变更"
    verb = prefix[1] if prefix else subject.partition(" ")[0]
    for title, verbs in CATEGORIES.items():
        if verb.lower() in verbs:
            return title
    return "其他变更"


def plain_text(subject):
    # Subjects can come from contributors. Keep each one a single plain list item.
    subject = re.sub(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", " ", subject)
    subject = " ".join(subject.split()).replace("@", "＠")
    return re.sub(r"([\\`*_\[\]()#!|~])", r"\\\1", html.escape(subject, quote=False))


def generate(tag):
    previous = previous_tag(tag)
    revision = f"refs/tags/{previous}..HEAD" if previous else "HEAD"
    log = git("log", "--no-merges", "--no-show-signature", "--no-decorate", "--no-color",
              "--encoding=UTF-8", "-z", "--format=%h%x00%s", revision, "--")
    sections = {title: [] for title in ("不兼容变更", *CATEGORIES, "其他变更")}
    fields = iter(log.split("\0"))
    # Keep release bodies bounded for the TV client's 1 MiB releases response limit.
    remaining = 6000
    omitted = 0
    for sha, subject in zip(fields, fields):
        entry = f"- {plain_text(subject)} (`{sha}`)"
        size = len(entry.encode("utf-8")) + 1
        if size > remaining:
            omitted += 1
            continue
        remaining -= size
        sections[category(subject)].append(entry)

    lines = [f"## `{previous}` → `{tag}`" if previous else f"## `{tag}`"]
    for title, entries in sections.items():
        if entries:
            lines.extend(["", f"### {title}", "", *entries])
    if omitted:
        lines.extend(["", f"另有 {omitted} 条提交，详见该版本的 Git 历史。"])
    if not log:
        lines.extend(["", "没有新的非合并提交。"])
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True, help="Release tag, e.g. v1.4.2-private")
    args = parser.parse_args()
    if not VERSION.fullmatch(args.tag):
        parser.error("expected vX.Y.Z-private")
    sys.stdout.reconfigure(encoding="utf-8")
    print(generate(args.tag))
