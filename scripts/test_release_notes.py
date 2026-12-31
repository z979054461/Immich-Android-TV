#!/usr/bin/env python3
"""Exercise release notes in a disposable, offline Git history."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from release_notes import category, plain_text


SCRIPT = Path(__file__).with_name("release_notes.py").resolve()
TAG = "v1.4.2-private"


class ReleaseNotesTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.repo = directory.name
        self.git("init", "-q", "--initial-branch=main")

    def git(self, *args):
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
             "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args],
            cwd=self.repo, check=True, capture_output=True,
        )

    def commit(self, subject):
        self.git("commit", "--allow-empty", "-m", subject)

    def notes(self, tag=TAG):
        return subprocess.check_output(
            [sys.executable, SCRIPT, "--tag", tag], cwd=self.repo, encoding="utf-8"
        )

    def test_reachable_previous_version_and_current_annotated_tag(self):
        self.commit("oldest")
        self.git("tag", "v1.2.0-private")
        self.commit("previous release")
        self.git("tag", "v1.4.0-private")
        self.git("checkout", "-b", "other")
        self.commit("unrelated")
        self.git("tag", "v9.0.0-private")
        self.git("checkout", "main")
        self.commit("Fix UTC timeline")
        self.git("tag", "v1.4.1-private-test")
        self.commit("docs: 写入说明\n\nprivate body")
        self.git("tag", "-a", TAG, "-m", "release")

        notes = self.notes()
        self.assertIn("v1.4.0-private", notes)
        self.assertIn("### 问题修复\n\n- Fix UTC timeline", notes)
        self.assertIn("### 文档与翻译\n\n- docs: 写入说明", notes)
        for text in ("previous release", "oldest", "unrelated", "private body"):
            self.assertNotIn(text, notes)

    def test_first_release_includes_side_branch_but_excludes_merge(self):
        self.commit("initial work")
        self.git("checkout", "-b", "topic")
        self.commit("feat(tv): new feature")
        self.git("checkout", "main")
        self.git("merge", "--no-ff", "-m", "merge topic", "topic")
        notes = self.notes()
        self.assertIn("### 其他变更\n\n- initial work", notes)
        self.assertIn("### 新增功能", notes)
        self.assertEqual(notes.count("new feature"), 1)
        self.assertNotIn("merge topic", notes)

    def test_oversize_commit_does_not_flood_the_update_feed(self):
        self.commit("docs: " + "文" * 2200)
        self.commit("fix: short")
        notes = self.notes()
        self.assertIn("short", notes)
        self.assertIn("另有 1 条提交", notes)
        self.assertLess(len(notes.encode("utf-8")), 7000)

    def test_no_new_commits(self):
        self.commit("old")
        self.git("tag", "v1.4.0-private")
        self.assertIn("没有新的非合并提交", self.notes())

    def test_rejects_invalid_tag(self):
        with self.assertRaises(subprocess.CalledProcessError):
            subprocess.run([sys.executable, SCRIPT, "--tag", "v1.2.3-private\n# text"],
                           cwd=self.repo, check=True, capture_output=True)


class SubjectTest(unittest.TestCase):
    def test_classification(self):
        self.assertEqual(category("feat(api)!: incompatible"), "不兼容变更")
        self.assertEqual(category("i18n: translate"), "文档与翻译")
        self.assertEqual(category("CI(build): assemble"), "构建与测试")
        self.assertEqual(category("Separate setup from enrollment"), "性能与重构")

    def test_subject_cannot_add_headings_links_or_mentions(self):
        text = plain_text("`@user`\r\n# <img> [title](url) &lt;\u202e")
        self.assertIn("&lt;img&gt;", text)
        self.assertIn("&amp;lt;", text)
        for raw in ("@user", "\n", "\r", "<img>", "[title]", "\u202e"):
            self.assertNotIn(raw, text)


if __name__ == "__main__":
    unittest.main()
