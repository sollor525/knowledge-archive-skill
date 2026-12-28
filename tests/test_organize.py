"""验证旧版知识库迁移、相对路径、模块配对和增量归档。"""

import json
import os
import re
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote

import test_archive as support
from test_archive import library, reading, sources


class ReadingTests(unittest.TestCase):
    """复用临时目录和 CLI，所有样例均为本地虚构资料。"""

    setUp = support.ArchiveTests.setUp
    cli = support.ArchiveTests.cli
    write = support.ArchiveTests.write
    stored = support.ArchiveTests.stored

    def legacy(self):
        """构造真实旧清单格式，包含未托管的笔记、用户配置和将被移出的附件。"""
        contents = {
            "docs/requirements/queue.md": "# 队列 · 需求\n[设计](../design/queue.md#重试)",
            "docs/design/queue.md": "# 队列 · 设计\n## 重试\n[需求](../requirements/queue.md)",
            "docs/report.pdf": "%PDF-1.5",
            "docs/testing.md": "# 工程验证",
            "docs/Code_Review.md": "# 版本差异",
            "docs/qa.md": "# 版本测试报告",
            "test/README.md": "# 检查流程",
            "docs/review/recommendations.md": "# 方案",
        }
        files = {}
        for name, text in contents.items():
            key = "项目/项目 A/工作区/" + name
            self.write(key, text, self.root)
            name_title = text.splitlines()[0].lstrip("# ")
            files[key] = dict(source=name, project=self.repo.name, topic="", version="工作区",
                              origin="工作区", category=sources.classify(name, name_title),
                              title=name_title, sha256=sources.digest(text.encode()),
                              updated="2025-06-03", branch="工作区", commit="",
                              workspace=sources.digest(os.fsencode(os.path.normcase(str(self.repo)))))
        self.write(library.HOME, "旧版目录", self.root)
        old = {"format": 1, "files": files,
               "indexes": {library.HOME: sources.digest("旧版目录".encode())}}
        self.write(".knowledge-archive/catalog.json", json.dumps(old), self.root)
        self.write(".obsidian/app.json", "{}", self.root)
        self.write("项目/项目 A/工作区/docs/个人笔记.md", "手写", self.root)
        return old

    def tree(self):
        """只比较文件内容，空目录不影响用户资料。"""
        return {p.relative_to(self.root).as_posix(): p.read_bytes()
                for p in self.root.rglob("*") if p.is_file()}

    def test_migration(self):
        """预览无副作用，正式整理保留个人资料和配置，第二次整理无变化。"""
        self.legacy()
        before = self.tree()
        self.assertIn("移出 6 份", self.cli("organize"))
        self.assertEqual(before, self.tree())
        self.cli("organize", "--apply")
        after = self.tree()
        self.assertEqual(after[".obsidian/app.json"], b"{}")
        self.assertEqual(after["项目/项目 A/工作区/docs/个人笔记.md"], "手写".encode())
        self.assertFalse(any(k.endswith(".pdf") or "/review/" in k or "/test/" in k for k in after))
        self.assertIn("文件变更 0 项", self.cli("organize", "--apply"))
        self.assertEqual(after, self.tree())
        self.cli("verify")
        self.assertIn("匹配 2 份", self.cli("search", "队列"))
        side = self.stored("docs/requirements/queue.md")
        design = self.stored("docs/design/queue.md")
        self.assertEqual(side.parent.name, "01-需求文档")
        self.assertEqual(design.parent.name, "模块设计")
        target = "../02-开发设计/模块设计/队列%20·%20设计.md"
        self.assertIn(f"[查看设计]({target})", side.read_text(encoding="utf-8"))
        self.assertIn(f"[设计]({target}#重试)", side.read_text(encoding="utf-8"))
        self.assertIn("../design/queue.md#重试", self.cli("read", side.relative_to(self.root).as_posix()))
        self.assertIn("| 队列 |", (side.parent.parent / reading.PROJECT).read_text(encoding="utf-8"))

    def test_protect_manual_migration_edits(self):
        """被过滤的旧文档也需核对人工编辑，不能用移出规则绕过冲突。"""
        self.legacy()
        self.write("项目/项目 A/工作区/docs/testing.md", "批注", self.root)
        before = self.tree()
        self.cli("organize", "--apply", fail=True)
        self.assertEqual(before, self.tree())

    def test_recover_removed_files(self):
        """模拟旧路径迁出后清单写失败，文件和目录页均应回到整理前状态。"""
        old = self.legacy()
        before = self.tree()
        updated, changes, _ = library.prepare(self.root, old, {}, organize=True)
        real = os.replace

        def fail_catalog(source, dest):
            """模拟最终提交清单时磁盘失败，不影响回退操作。"""
            if Path(dest).name == library.CATALOG:
                raise OSError("磁盘故障")
            return real(source, dest)

        with patch.object(library.os, "replace", side_effect=fail_catalog):
            with self.assertRaises(OSError):
                library.commit(self.root, old, updated, changes)
        self.assertEqual(before, self.tree())
        self.cli("verify")

    def test_versions(self):
        """同一来源的版本可按阅读偏好单列，不丢失检索能力。"""
        for version in ("旧版", "新版"):
            self.write("docs/modules/cache.md", "# 缓存模块设计\n" + version)
            self.cli("archive", "docs", "--version", version, "--apply")
        self.cli("organize", "--prefer-version", "新版", "--apply")
        self.assertIn("/02-开发设计/版本参考/旧版/", self.cli("search", "缓存", "--version", "旧版"))
        self.assertIn("/02-开发设计/模块设计/", self.cli("search", "缓存", "--version", "新版"))
        self.assertIn("不变 1", self.cli("archive", "docs", "--version", "新版", "--apply"))
        self.cli("verify")

    def test_filters_and_incremental_links(self):
        """筛选不误伤英文普通单词。补录、改标题和重写链接不改变代码和原文行号。"""
        raw = ("# 缓存运维\n[查看](other.md#失效)\n[下载](outside.pdf)\n"
               "行内 \x60[例子](ignore.md)\x60\n\x60\x60\x60md\n[例子](ignore.md)\n\x60\x60\x60\n")
        self.write("docs/overview.md", raw)
        for name in ("latest.md", "preview.markdown", "contest.MD"):
            self.write("docs/" + name, "# 操作手册 " + name)
        for name in ("test_run.md", "review.MD", "TESTS/setup.md", "API评审.md", "APIReview.md",
                     "UserTestReport.md", "自测报告.md", "质量单测.md", "CodeReviews/header.md",
                     "x-TEST.md", "tests.md", "img.jpg", "release.html", "test1.md", "Review2026.md"):
            self.write("docs/" + name, "# 不入库")
        self.write("docs/quality.md", "# 项目 Review 记录")
        self.write("docs/plan.md", "# DesignReview")
        self.write("docs/notes.md", "# ReviewNotes")
        self.write("docs/legacy.md", "支付测试计划\n=======")
        self.write("docs/invoice.md", "## 支付评审意见")
        self.write("docs/cases.md", "### 测试用例")
        self.write("docs/meta.md", "---\ntitle: '业务测试报告'\n---\n# 记录")
        self.write("docs/preview.markdown", "# 正式需求\n## 测试策略\n正文不应决定是否收录")
        self.cli("archive", "docs", "--apply")
        self.assertEqual(len(library.load(self.root)["files"]), 6)
        self.write("docs/other.md", "# 配置手册\n## 说明")
        self.cli("archive", "docs/other.md", "--apply")
        page = self.stored("docs/overview.md")
        view = page.read_text(encoding="utf-8")
        self.assertIn("[查看](配置手册.md)", view)
        self.assertNotIn("outside.pdf", view)
        self.assertEqual(view.count("[例子](ignore.md)"), 2)
        self.write("docs/other.md", "# 配置操作手册\n## 失效")
        self.cli("archive", "docs/other.md", "--apply")
        self.assertFalse((page.parent / "配置手册.md").exists())
        self.assertIn("配置操作手册.md#失效", page.read_text(encoding="utf-8"))
        record = library.documents(library.load(self.root))[page.relative_to(self.root).as_posix()]
        self.assertEqual(reading.original(record, page.read_bytes()), raw.encode())
        self.cli("verify")

    def test_topic_and_same_titles(self):
        """同标题的两份资料不会碰撞。共享笔记用扁平目录，项目更新不改动专题。"""
        self.write("docs/api/a.md", "# 使用说明\n样例一")
        self.write("docs/api/b.md", "# 使用说明\n样例二")
        self.cli("archive", "docs", "--apply")
        self.assertNotEqual(self.stored("docs/api/a.md"), self.stored("docs/api/b.md"))
        self.write("notes/guide.md", "# 原理讲解")
        self.cli("archive", "notes", "--topic", "检索", "--apply")
        topic = self.root / "技术知识/检索/原理讲解.md"
        self.assertTrue(topic.exists())
        topic.write_text("我的批注", encoding="utf-8")
        self.write("docs/api/a.md", "# 使用说明\n更新一")
        self.cli("archive", "docs", "--apply")
        self.assertEqual(topic.read_text(encoding="utf-8"), "我的批注")
        self.cli("verify", fail=True)

    def test_partial_version_and_mixed_extensions(self):
        """新版本只有设计或只有需求时不能跨版本错配。两种 Markdown 后缀均可配对。"""
        self.write("docs/requirements/queue.md", "# 任务队列 · 需求")
        self.write("docs/design/queue.markdown", "# 任务队列 · 设计")
        self.cli("archive", "--version", "v1", "docs", "--apply")
        self.assertIn("查看设计", self.stored("docs/requirements/queue.md").read_text(encoding="utf-8"))
        self.cli("archive", "--version", "v2", "docs/design", "--apply")
        self.cli("organize", "--prefer-version", "v2", "--apply")
        output = self.cli("search", "任务队列")
        self.assertNotIn("查看设计", self.stored("docs/requirements/queue.md").read_text(encoding="utf-8"))
        self.assertIn("· v2 ·", output)
        self.assertIn("· v1 ·", output)
        self.cli("archive", "--version", "v3", "docs/requirements", "--apply")
        self.cli("organize", "--prefer-version", "v3", "--apply")
        self.assertNotIn("模块需求与设计对照", (self.root / "项目/项目 A/00-项目索引.md").read_text(encoding="utf-8"))
        self.cli("verify")

    def test_shared_reuse(self):
        """批量导入复用完全相同的专题，不会把后续项目私有修改写入共享区。"""
        self.write("docs/notes/db.md", "# 数据库设计\n共享原文")
        self.cli("archive", "docs/notes", "--topic", "数据库", "--apply")
        self.write("docs/intro.md", "# 使用说明")
        self.assertIn("不变 1", self.cli("archive", "docs", "--apply"))
        self.assertIn("匹配 1 份", self.cli("search", "数据库"))
        self.write("docs/notes/db.md", "# 数据库设计\n项目私有备注")
        self.cli("archive", "docs", "--apply")
        self.assertIn("匹配 0 份", self.cli("search", "--topic", "数据库", "项目私有"))
        self.assertIn("匹配 1 份", self.cli("search", "--project-only", "项目私有"))

    def test_latest_preserves_one_copy_and_delivery(self):
        """原位升级保留用途和阅读路径，拒绝回退及覆盖手工修改。"""
        name = "docs/system.md"
        self.write(name, "# 系统概要设计\n\n## 工作流程\n\n控制服务检查策略和权限后提交请求。")
        args = ("archive", "--latest", "--version", "v1", "--require", "概要设计", name)
        self.cli(*args)
        self.assertFalse(self.root.exists())
        self.cli(*args, "--apply")
        path = self.stored(name)
        revised = "# 系统概要设计\n\n## 工作流程\n\n控制服务检查权限，提交请求并校验设备回执。"
        self.write(name, revised)
        self.cli("archive", "--latest", "--version", "v2", name, "--apply")
        self.assertEqual(self.stored(name), path)
        info = next(iter(library.load(self.root)["files"].values()))
        self.assertEqual(info["version"], "v2")
        self.assertEqual(info["delivery"], ["概要设计"])
        self.assertEqual(reading.original(info, path.read_bytes()), revised.encode())
        before = self.tree()
        self.cli("archive", "--latest", name, "--apply")
        self.cli(*args, "--apply", fail=True)
        self.assertEqual(self.tree(), before)
        self.cli("verify")
        path.write_bytes(path.read_bytes() + b"\nLocal note\n")
        before = self.tree()
        self.cli("archive", "--latest", name, "--apply", fail=True)
        self.assertEqual(self.tree(), before)

    def test_latest_rename_requires_consistent_references(self):
        """改名必须明确给出映射，包含引用文档也不能让未修正的链接丢失。"""
        old, new, guide = "docs/design/a.md", "docs/design/b.md", "docs/design/index-page.md"
        self.write(old, "# 服务设计\n\n按请求号核对结果。")
        self.write(guide, "# 调用流程设计\n\n[服务设计](a.md)")
        self.cli("archive", "--latest", old, guide, "--apply")
        path = self.stored(old)
        before = self.tree()
        (self.repo / old).rename(self.repo / new)
        self.cli("archive", "--latest", new, "--apply", fail=True)
        args = ("archive", "--latest", "--rename", old, new, new)
        self.cli(*args, "--apply", fail=True)
        self.cli(*args, guide, "--apply", fail=True)
        self.assertEqual(before, self.tree())
        self.write(guide, "# 调用流程设计\n\n[服务设计](b.md)")
        self.cli(*args, guide, "--apply")
        self.assertEqual(self.stored(new), path)
        self.assertIn(path.name, self.stored(guide).read_text(encoding="utf-8"))
        before = self.tree()
        self.cli(*args, guide, "--apply")
        self.assertEqual(before, self.tree())
        self.cli("verify")

    def test_latest_protects_existing_history_and_shared_topics(self):
        """有多个历史版本时不猜测覆盖目标，专题和历史快照沿用显式归档。"""
        name = "docs/design/queue.md"
        self.write(name, "# 队列设计\n\n保存任务并返回编号。")
        for version in ("v1", "v2"):
            self.cli("archive", "--version", version, name, "--apply")
        before = self.tree()
        for flags in ((), ("--ref", "HEAD"), ("--topic", "队列")):
            self.cli("archive", "--latest", *flags, name, "--apply", fail=True)
        self.assertEqual(before, self.tree())

    def test_latest_scopes_updates_to_one_project(self):
        """仅更新所选项目，其他项目的批注保留在原处。"""
        name = "docs/design/job.md"
        self.write(name, "# 任务设计\n\n检查任务状态。")
        self.cli("archive", "--latest", name, "--apply")
        other = self.base / "项目 B"
        self.write(name, "# 任务设计\n\n记录处理结果。", other)
        self.cli("archive", "--latest", name, "--apply", cwd=other)
        self.cli("verify")
        note = self.stored(name)
        note.write_bytes(note.read_bytes() + b"\nLocal note\n")
        before = self.tree()
        self.write(name, "# 任务设计\n\n记录结果并更新任务状态。", other)
        self.cli("archive", "--latest", name, "--apply", cwd=other)
        after = self.tree()
        for key in before:
            if key.startswith("项目/项目 A/") or key == library.HOME:
                self.assertEqual(before[key], after[key])

    def test_navigation_coverage(self):
        """从首页遍历全部内部导航，确保每个已登记的目录与正文都可打开。"""
        for name in ("docs/requirements/item.md", "docs/design/item.md", "docs/releases/v1/install.md",
                     "docs/deploy/setup.md", "docs/modules/info.md", "docs/api/a.md"):
            self.write(name, "# " + Path(name).stem)
        self.cli("archive", "docs", "--apply")
        queue = [self.root / library.HOME]
        found = set()
        while queue:
            doc = queue.pop().resolve()
            if doc in found:
                continue
            found.add(doc)
            for link in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
                queue.append(doc.parent / unquote(link))
        self.assertEqual(found, set(self.root.rglob("*.md")))


if __name__ == "__main__":
    unittest.main()
