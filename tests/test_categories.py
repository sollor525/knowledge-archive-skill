"""用隔离库验证五类项目资料的收录范围、更新和旧版迁移。"""

import json
import unittest
from urllib.parse import unquote

import test_archive as support
from test_archive import library, reading, sources
from categories import ACCEPTANCE, DESIGN, FOLDERS, INTEGRATION, OPERATIONS, REQUIREMENTS


class CategoryTests(unittest.TestCase):
    """只读取本用例生成的文档和清单。"""

    setUp = support.ArchiveTests.setUp
    cli = support.ArchiveTests.cli
    write = support.ArchiveTests.write
    stored = support.ArchiveTests.stored

    def test_project_layout(self):
        """混合导入只生成五个项目栏目。同一模块下的接口、运维和验收各归其类。"""
        docs = {
            "requirements.md": ("产品需求", REQUIREMENTS),
            "architecture.md": ("概要设计", DESIGN),
            "design/detailed.md": ("详细设计说明书", DESIGN),
            "modules/core.md": ("核心模块设计", DESIGN),
            "modules/api-design.md": ("Binary API 模块设计", DESIGN),
            "modules/cli-design.md": ("CLI 模块设计", DESIGN),
            "modules/queue.md": ("队列", DESIGN),
            "modules/agent-test-plan.md": ("采集测试方案", ACCEPTANCE),
            "tests/auth/UserTestCases.md": ("登录测试用例", ACCEPTANCE),
            "tests/acceptance.md": ("上线验收清单", ACCEPTANCE),
            "modules/BinaryAPI.md": ("插件 Binary API", INTEGRATION),
            "modules/openAPI.md": ("管理接口", INTEGRATION),
            "protocols/syslog.md": ("事件", INTEGRATION),
            "api/tool_cli.md": ("CLI 命令参考", OPERATIONS),
            "releases/v1/06-cli.md": ("操作命令", OPERATIONS),
            "modules/runbook.md": ("运行维护", OPERATIONS),
        }
        for name, (title, _) in docs.items():
            body = "# " + title + "\n"
            if name == "modules/queue.md":
                body += "## 职责\n缓存输入\n## 处理流程\n按优先级交付\n"
            self.write("docs/" + name, body)
        for name, title in {
            "design/README.md": "设计文档索引", "design/weekly.md": "本周同步",
            "modules/report.md": "本轮结果", "modules/run.md": "部署测试结果说明",
            "modules/queue2.md": "队列\n本次测试通过 12 项", "modules/draft.md": "零散备忘",
            "tests/results.md": "测试用例", "modules/note.md": "周会记录",
            "tests/benchmark-report.md": "测试方案", "tests/log.md": "执行记录",
            "modules/progress.md": "同步记录", "modules/api-review.md": "接口文档",
            "modules/traces.md": "流量\n```\n## 职责\n## 处理流程\n```",
            "modules/feature-todo.md": "需求", "modules/scratch.md": "单次运行",
        }.items():
            self.write("docs/" + name, "# " + title)
        self.cli("archive", "docs", "--apply")
        project = self.root / "项目" / self.repo.name
        self.assertEqual({p.name for p in project.iterdir() if p.is_dir()}, set(FOLDERS.values()))
        saved = library.load(self.root)["files"]
        self.assertEqual(len(saved), len(docs))
        for item in saved.values():
            expected = docs[item["source"][5:]][1]
            self.assertEqual(item["category"], expected, item)
            self.assertEqual(item["path"].split("/")[2], FOLDERS[expected])
        self.assertEqual(self.stored("docs/architecture.md").parent.name, "概要设计")
        self.assertEqual(self.stored("docs/design/detailed.md").parent.name, "详细设计")
        self.assertEqual(self.stored("docs/modules/core.md").parent.name, "模块设计")
        self.assertIn("Binary API", self.cli("search", "--category", "接口", "Binary"))
        self.assertIn("CLI 命令参考", self.cli("search", "--category", "运维", "CLI"))
        self.assertIn("文件变更 0 项", self.cli("organize"))
        self.cli("verify")

    def test_acceptance_and_reports(self):
        """同一测试目录保留可复用的方法和正式验收判据，过滤只有执行数据的报告。"""
        items = [
            ("TestPlan.md", "接口联调", "", ACCEPTANCE),
            ("test-plan.md", "登录测试方案", "## 前置条件\n## 执行步骤\n## 预期值\n## 历史测试结果", ACCEPTANCE),
            ("acceptance.md", "第 3 轮验收", "全部 100 项通过。", ""),
            ("acceptance.md", "验收", "通过数 21，失败数 2。", ""),
            ("rest.md", "队列 REST 接口", "", INTEGRATION),
            ("api.md", "Binary API 参考", "", INTEGRATION),
            ("cli.md", "CLI 命令参考", "", OPERATIONS),
            ("criteria.md", "设备验收报告", "## 范围\n## 验收依据\n## 结论", ACCEPTANCE),
            ("signoff.md", "设备验收报告", "仅记录本次执行通过", ""),
            ("benchmarks.md", "性能基准", "## 测试环境\n## 操作步骤\n## 判定标准", ACCEPTANCE),
            ("TestResults.md", "发布验收方案", "", ""),
            ("check.md", "接口测试结果说明", "", ""),
            ("raw.md", "复测记录", "", ""),
            ("deployment-verification.md", "系统验收", "## 本次实测\n## 结果", ""),
            ("report-20261203.md", "接口验收", "## 接口\n## 输出", ""),
            ("run.md", "设备部署", "## 实测结果\n## 运行日志", ""),
        ]
        for name, title, body, expected in items:
            with self.subTest(name=name):
                actual = sources.classify("docs/tests/" + name, title, body.encode())
                self.assertEqual(actual, expected)

    def test_manual_category(self):
        """人工确认只允许五类，不能绕开结果过滤或把 Binary API、CLI 参考分错。"""
        path = "docs/queue.md"
        self.write(path, "# 队列\n说明")
        self.cli("archive", path, fail=True)
        self.cli("archive", path, "--category", "模块专题", fail=True)
        self.cli("archive", path, "--category", "设计", "--apply")
        self.assertIn("不变 1", self.cli("archive", path, "--apply"))
        self.assertIn("文件变更 0 项", self.cli("organize"))
        self.write("docs/metrics.md", "# 设备测试结果说明")
        self.cli("archive", "docs/metrics.md", "--category", "测试验收", fail=True)
        self.write(path, "# 新版 CLI 手册")
        self.cli("archive", path, "--apply")
        self.assertEqual(self.stored(path).parent.name, FOLDERS[OPERATIONS])
        self.write(path, "# Binary API 参考")
        self.cli("archive", path, "--category", "部署", "--apply")
        self.assertEqual(self.stored(path).parent.name, FOLDERS[INTEGRATION])

    def test_migrate_from_mixed_module_directory(self):
        """原先标成模块的文档按原文重新判定，排除单次结果后保持跨类链接可读。"""
        raw = {"api.md": "# Binary API 参考\n[命令](cli.md) · [结果](latest.md)",
               "cli.md": "# CLI 手册", "latest.md": "# 设备测试结果说明"}
        # 使用含旧分类的清单，模拟以前没有过滤掉的结果页。
        files = {}
        for name, text in raw.items():
            source = "docs/modules/" + name
            key = f"项目/{self.repo.name}/v1/{source}"
            path = f"项目/{self.repo.name}/03-模块专题/{name}"
            self.write(path, text, self.root)
            files[key] = dict(source=source, project=self.repo.name, topic="", version="v1",
                              category="模块", title=text.splitlines()[0][2:], origin="工作区",
                              sha256=sources.digest(text.encode()), path=path, updated="", branch="",
                              commit="", workspace="", edits=[], saved=sources.digest(text.encode()))
        self.write(".knowledge-archive/catalog.json", json.dumps(
            {"format": 2, "files": files, "indexes": {}}), self.root)
        self.assertIn("旧目录", self.cli("verify"))
        self.assertIn("移出 1 份", self.cli("organize"))
        self.cli("organize", "--apply")
        api = self.stored("docs/modules/api.md")
        self.assertEqual(api.parent.name, FOLDERS[INTEGRATION])
        view = api.read_text(encoding="utf-8")
        target = unquote(view.split("[命令](")[1].split(")")[0])
        self.assertEqual((api.parent / target).resolve(), self.stored("docs/modules/cli.md"))
        self.assertNotIn("latest.md", view)
        record = library.documents(library.load(self.root))[api.relative_to(self.root).as_posix()]
        self.assertEqual(reading.original(record, api.read_bytes()), raw["api.md"].encode())
        self.assertIn("文件变更 0 项", self.cli("organize"))
        self.cli("verify")
