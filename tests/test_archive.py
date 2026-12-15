"""使用隔离的本地文件、Git 仓库与命令行验证归档和开发检索。"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "knowledge-archive" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import library
import reading
import sources


class ArchiveTests(unittest.TestCase):
    """每个用例独立创建用户目录、项目和目标库，所有写入均留在临时目录。"""

    def setUp(self):
        """隔离宿主配置，防止测试读写实际知识库。"""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.repo = self.base / "项目 A"
        self.root = self.base / "知识库"
        self.repo.mkdir()
        self.config = self.base / "config.json"
        self.config.write_text(json.dumps({"root": str(self.root)}), encoding="utf-8")
        self.env = dict(os.environ, HOME=str(self.base), KNOWLEDGE_ARCHIVE_CONFIG=str(self.config),
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, PYTHONUTF8="1")
        for name in ("KNOWLEDGE_ARCHIVE_ROOT", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            self.env.pop(name, None)

    def cli(self, *args, cwd=None, fail=False):
        """调用真实入口，检查退出码及错误信息，返回合并输出。"""
        result = subprocess.run([sys.executable, "-B", str(SCRIPTS / "kb.py"), *args],
                                cwd=cwd or self.repo, env=self.env, text=True,
                                encoding="utf-8", capture_output=True)
        text = result.stdout + result.stderr
        self.assertEqual(bool(result.returncode), fail, text)
        self.assertNotIn("Traceback", text)
        return text

    def write(self, name, body, repo=None):
        """准备原件并返回路径，保留原始换行。"""
        path = (repo or self.repo) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body.encode("utf-8"))
        return path

    def stored(self, name):
        """按源路径查找当前项目的唯一阅读副本。"""
        files = library.documents(library.load(self.root))
        paths = [k for k, v in files.items() if v["source"] == name and v["project"] == self.repo.name]
        self.assertEqual(len(paths), 1)
        return self.root / paths[0]

    def test_preview_apply_update_and_repeat(self):
        """预览无写入，归档保留字节，重复归档不触碰清单，修改后正确更新。"""
        path = self.write("docs/design/app.md", "# 服务设计\r\n默认配置\r\n")
        self.assertIn("仅预览", self.cli("archive", "docs"))
        self.assertFalse(self.root.exists())
        self.cli("archive", "docs", "docs/design/app.md", "--apply")
        item = next(iter(library.load(self.root)["files"].values()))
        self.assertEqual(path.read_bytes(), reading.original(item, self.stored("docs/design/app.md").read_bytes()))
        before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.root.rglob("*") if p.is_file()}
        self.assertIn("不变 1", self.cli("archive", "docs", "--apply"))
        self.assertEqual(before, {p: (p.stat().st_mtime_ns, p.read_bytes())
                                  for p in self.root.rglob("*") if p.is_file()})
        self.write("docs/design/app.md", "# 服务设计\n更新配置\n")
        self.assertIn("更新 1", self.cli("archive", "docs", "--apply"))
        self.assertIn("更新配置", self.cli("search", "更新配置", "--category", "设计"))
        self.assertIn("校验通过", self.cli("verify"))

    def test_scope_shared_and_multiple_projects(self):
        """普通目录按项目隔离，专题可共享，跨项目查询必须主动扩大范围。"""
        other = self.base / "第二个项目"
        self.write("docs/design/a.md", "# 第一份记录\n第一项目私有内容")
        self.write("docs/design/a.md", "# 第二份记录\n第二项目私有内容", other)
        self.write("guide/db.md", "# 索引原理\n共同知识")
        self.cli("archive", "docs", "--apply")
        self.cli("archive", "guide", "--topic", "数据库", "--apply")
        self.cli("archive", "docs", "--apply", cwd=other)
        output = self.cli("search", cwd=other)
        self.assertIn("第二份记录", output)
        self.assertNotIn("第一份记录", output)
        self.assertIn("索引原理", output)
        self.assertNotIn("索引原理", self.cli("search", "--project-only", cwd=other))
        self.assertIn("第一项目私有内容", self.cli("search", "--all", "私有", cwd=other))
        self.assertIn("共同知识", self.cli("search", "--topic", "数据库", "共同", cwd=other))
        self.assertIn("第二份记录", self.cli("--project", other.name, "search", "--project-only"))

    def test_alias_and_same_basename(self):
        """不同目录的同名项目不会混用，个人别名和自动归档偏好只对绑定目录有效。"""
        other = self.base / "two" / self.repo.name
        self.write("docs/design/a.md", "# 原项目")
        self.write("docs/design/a.md", "# 同名另一个项目", other)
        self.cli("archive", "docs", "--apply")
        self.assertIn("同名项目", self.cli("archive", "docs", "--apply", cwd=other, fail=True))
        self.cli("search", cwd=other, fail=True)
        cfg = {"root": str(self.root), "projects": {str(other): {"name": "另一个", "auto_archive": True}}}
        self.config.write_text(json.dumps(cfg), encoding="utf-8")
        self.assertIn("已启用", self.cli("status", cwd=other))
        self.assertIn("未启用", self.cli("--root", str(self.root), "status", cwd=other))
        self.cli("archive", "docs", "--apply", cwd=other)
        self.assertIn("同名另一个项目", self.cli("search", cwd=other))
        self.assertNotIn("同名另一个项目", self.cli("search"))

    def test_manual_edits_and_index_conflicts(self):
        """发现人工批注、未管理文件或手改索引时，整批预检停止。"""
        self.write("docs/design/b.md", "# 原始")
        self.cli("archive", "docs", "--apply")
        self.write("docs/design/a.md", "# 另一个")
        current = self.stored("docs/design/b.md")
        original = current.read_bytes()
        added = current.parent / "另一个.md"
        current.write_bytes(b"hand note")
        self.cli("archive", "docs", "--apply", fail=True)
        self.assertFalse(added.exists())
        self.assertEqual(self.stored("docs/design/b.md").read_bytes(), b"hand note")
        self.cli("verify", fail=True)
        self.assertIn("摘要不一致", self.cli("read", current.relative_to(self.root).as_posix()))
        current.write_bytes(original)
        added.write_bytes(b"unmanaged")
        self.cli("archive", "docs", "--apply", fail=True)
        self.assertEqual(added.read_bytes(), b"unmanaged")
        (self.root / library.HOME).write_bytes(b"private index")
        self.cli("archive", "docs/design/b.md", "--apply", fail=True)
        self.assertEqual((self.root / library.HOME).read_bytes(), b"private index")

    def test_markdown_only_and_relative_links(self):
        """过滤附件与测试报告，保留正文和外链。标题特殊字符不能破坏索引。"""
        self.write("notes/例子 (一)#.md", "# 示例设计 [笔记]\n[源码](sample.c)\n[另一份](other.md)")
        self.write("notes/other.md", "# 配置手册 (二)\n[外部](https://example.org/document.pdf)")
        for name in ("sample.c", "sample.pdf", "list.csv", ".hidden.md", "sample.zip",
                     "testing.md", "tests/README.md", "复查报告.md", "x_rEvIeW.md"):
            self.write("notes/" + name, "# 此文件不应归档")
        self.write("notes/memo.md", "# 测试计划")
        self.cli("archive", "notes", "--apply")
        self.cli("archive", "notes/sample.c", "--apply", fail=True)
        self.cli("archive", "notes/sample.pdf", "--apply", fail=True)
        self.cli("archive", "notes/other.md", "--topic", "样例", "--apply")
        self.assertEqual(len(library.load(self.root)["files"]), 4)
        self.assertIn("匹配 0 份", self.cli("search", "此文件不应归档"))
        for page in self.root.rglob("*.md"):
            text = page.read_text(encoding="utf-8")
            for url in re.findall(r"\]\(([^)]+)\)", text):
                if not url.startswith(("#", "https:")):
                    self.assertTrue((page.parent / unquote(url)).is_file(), url)
        self.assertIn("关联资料", (self.root / "项目/项目 A/00-项目索引.md").read_text(encoding="utf-8"))

    def test_sensitive_or_bad_inputs(self):
        """拒绝包含明显凭据、非法路径、保留设备名及错误文件类型的输入。"""
        self.write("docs/design/a.md", "# 文件\npassword=" + "x" * 22)
        self.write("data.pcap", "test")
        result = self.cli("archive", "docs", "--apply", fail=True)
        self.assertNotIn("x" * 22, result)
        self.assertFalse(self.root.exists())
        for name in ("../outside.md", ".hidden/notes.md", "C:\\foo", "/etc/file", "CON.md",
                     "docs/report.", "data.pcap", ".", "docs/../hello.md"):
            self.cli("archive", name, "--apply", fail=True)
        self.cli("read", "../config.json", fail=True)
        self.cli("--project", "../alias", "status", fail=True)
        self.cli("--root", str(self.repo / "vault"), "archive", "docs", fail=True)

    @unittest.skipIf(os.name == "nt", "创建符号链接可能需要额外系统权限")
    def test_links_case_and_catalog(self):
        """拒绝链接、Windows 文件名冲突和损坏的知识库清单。"""
        self.write("docs/design/A.md", "one")
        link = self.repo / "docs/design/b.md"
        link.symlink_to(self.config)
        self.cli("archive", "docs", fail=True)
        link.unlink()
        with self.assertRaises(ValueError):
            library.check_names(["docs/design/A.md", "docs/design/a.md"])
        self.root.mkdir()
        (self.root / "项目").symlink_to(self.repo, target_is_directory=True)
        self.cli("archive", "docs", "--apply", fail=True)
        self.assertFalse((self.repo / self.repo.name).exists())
        (self.root / "项目").unlink()
        meta = self.root / library.META / library.CATALOG
        meta.write_text("{}", encoding="utf-8")
        self.cli("archive", "docs", "--apply", fail=True)

    def test_rank_and_lines(self):
        """同名模块优先，区分正文和路径，按原行号读取指定片段。"""
        self.write("docs/design/auto.md", "# 自动 Task Queue · 设计\n共同关键词")
        self.write("docs/design/task_queue.md", "# Task Queue · 设计\n独有内容\n末行")
        self.cli("archive", "docs", "--apply")
        result = self.cli("search", "Task", "queue", "--limit", "1")
        self.assertIn("Task Queue · 设计.md", result)
        self.assertNotIn("自动 Task Queue", result)
        self.assertIn("L2", self.cli("search", "独有内容"))
        output = self.cli("read", result.splitlines()[1],
                          "--start", "2", "--lines", "1")
        self.assertIn("独有内容", output)
        self.assertNotIn("末行", output)

    def test_lock_and_rollback(self):
        """互斥写入，模拟发布清单前失败并校验旧原件和清单完全恢复。"""
        self.write("docs/design/a.md", "old")
        self.cli("archive", "docs", "--apply")
        with library.locked(self.root):
            self.cli("archive", "docs", "--apply", fail=True)
        self.write("docs/design/a.md", "new")
        self.write("docs/design/b.md", "created")
        docs = sources.collect(self.repo, self.repo.name, ["docs"], None, None, None, None)
        old = library.load(self.root)
        new, changes, _ = library.prepare(self.root, old, docs)
        real_replace = os.replace

        def fail_manifest(src, dst):
            """仅对清单注入一次故障，其他文件正常落盘和回退。"""
            if Path(dst).name == library.CATALOG:
                raise OSError("模拟磁盘写入失败")
            return real_replace(src, dst)

        with patch.object(library.os, "replace", side_effect=fail_manifest):
            with self.assertRaises(OSError):
                library.commit(self.root, old, new, changes)
        self.assertEqual(library.load(self.root), old)
        self.assertEqual(reading.original(next(iter(old["files"].values())),
                                          self.stored("docs/design/a.md").read_bytes()), b"old")
        self.assertFalse((self.stored("docs/design/a.md").parent / "b.md").exists())
        self.cli("verify")

    @unittest.skipUnless(shutil.which("git"), "需要本地 Git")
    def test_git_ref_and_untracked(self):
        """从子目录读取指定 Git 版本，不改变分支或未提交文件，未跟踪资料单列。"""
        def git(*args):
            """在隔离的测试仓库中执行 Git 并返回文本。"""
            return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env,
                                           stderr=subprocess.STDOUT, text=True).strip()

        git("init")
        git("symbolic-ref", "HEAD", "refs/heads/main")
        source = self.write("docs/deploy/setup.md", "# 离线安装\n历史版本")
        self.write("docs/test/doc.md", "# 回归样本")
        self.write("docs/module_review.md", "# 评估信息")
        self.write("docs/guide.pdf", "PDF")
        git("add", "docs")
        git("-c", "user.name=Tester", "-c", "user.email=test@example.invalid", "commit", "-m", "test")
        git("branch", "feature/one")
        self.write("docs/deploy/setup.md", "# 离线安装\n未提交版本")
        self.write("docs/design/new.md", "补充文档")
        before = git("status", "--porcelain")
        self.cli("archive", "--ref", "feature/one", "docs", "--apply", cwd=source.parent)
        self.cli("archive", "docs", "--apply")
        self.assertEqual(len(library.load(self.root)["files"]), 3)
        self.assertEqual(before, git("status", "--porcelain"))
        self.assertEqual("main", git("symbolic-ref", "--short", "HEAD"))
        self.assertIn("历史版本", self.cli("search", "历史版本", "--version", "feature/one"))
        self.assertIn("未提交版本", self.cli("search", "未提交版本", "--version", "main"))
        self.assertIn("补充文档", self.cli("search", "补充文档", "--version", "工作区"))
        self.assertIn("离线安装", self.cli("search", "--category", "部署"))
        git("add", "docs/design/new.md")
        git("-c", "user.name=Tester", "-c", "user.email=test@example.invalid", "commit", "-m", "docs")
        self.write("docs/design/new.md", "补充文档已更新")
        self.assertIn("更新 1", self.cli("archive", "docs/design/new.md", "--apply"))
        self.assertIn("匹配 1 份", self.cli("search", "补充文档"))
        self.assertIn("补充文档已更新", self.cli("search", "补充文档", "--version", "工作区"))
        self.cli("verify")


if __name__ == "__main__":
    unittest.main()
