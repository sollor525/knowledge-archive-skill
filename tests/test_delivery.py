"""在独立源项目与临时知识库间测试交付检查和任务导航。"""

import unittest
from urllib.parse import unquote

import test_archive as support
from test_archive import library


class DeliveryTests(unittest.TestCase):
    """通过真实命令行核对交付前后的文件和索引，不读写个人配置。"""

    setUp = support.ArchiveTests.setUp
    cli = support.ArchiveTests.cli
    write = support.ArchiveTests.write
    stored = support.ArchiveTests.stored

    def home(self):
        """从知识库读回发布后的项目入口，解码相对路径以便检查。"""
        page = self.root / "项目" / self.repo.name / "00-项目索引.md"
        return unquote(page.read_text(encoding="utf-8"))

    def test_complete_in_source_then_read_without_repo(self):
        """缺口在源项目补齐后才能发布，离开原仓库后仍能从任务入口找到产品与操作说明。"""
        paper = self.write("docs/white-paper.md", "# 订单服务\n用于查询订单。[操作手册](guide.md)\n")
        command = ("archive", "docs", "--version", "v2", "--require", "白皮书,使用说明")
        self.assertIn("未找到交付内容 使用说明", self.cli(*command, "--apply", fail=True))
        self.assertFalse(self.root.exists())
        self.assertIn("未找到交付内容 需求", self.cli("archive", "docs", "--require", "需求", fail=True))
        self.write("docs/guide.md", "# 订单用户手册\n登录后选择订单列表，打开记录查看状态。\n")
        self.assertIn("仅预览", self.cli(*command))
        self.assertFalse(self.root.exists())
        self.cli(*command, "--apply")
        paper.unlink()
        (self.repo / "docs/guide.md").unlink()
        self.cli("organize", "--apply")
        homepage = self.home()
        self.assertIn("按任务查阅", homepage)
        self.assertIn("### v2", homepage)
        for name, folder, role in (("white-paper", "01-需求文档", "白皮书"),
                                   ("guide", "05-部署与运维", "使用说明")):
            doc = self.stored("docs/" + name + ".md")
            self.assertEqual(doc.parent.name, folder)
            row = next(line for line in homepage.splitlines() if line.startswith("| " + role + " |"))
            self.assertIn(folder + "/" + doc.name, row)
        copy = self.stored("docs/white-paper.md")
        self.assertIn("../05-部署与运维/订单用户手册.md", unquote(copy.read_text(encoding="utf-8")))
        self.assertIn("guide.md", self.cli("read", str(copy.relative_to(self.root))))
        self.assertIn("校验通过", self.cli("verify"))

    def test_combined_guide_and_updates(self):
        """合订手册允许一文多用。窄范围复核不丢旧入口，正文移除章节后不再列出旧用途。"""
        content = "# 编译、部署与维护手册\n## 编译\n运行 make。\n## 部署\n运行 install。\n"
        name = "docs/manual.md"
        self.write(name, content + "## 维护\n待补充\n")
        self.assertIn("未找到交付内容 维护", self.cli("archive", name, "--require", "编译,部署,维护", fail=True))
        self.write(name, content + "## 维护\n每日检查服务状态。\n")
        self.cli("archive", name, "--require", "编译，部署", "--apply")
        self.cli("archive", name, "--require", "维护", "--apply")
        for role in ("编译", "部署", "维护"):
            self.assertIn("| " + role + " |", self.home())
        self.assertIn("不变 1", self.cli("archive", name, "--require", "维护,编译,部署", "--apply"))
        self.write(name, "# 编译指南\n在项目目录运行 make。\n")
        self.cli("archive", name, "--require", "编译", "--apply")
        self.assertNotIn("| 维护 |", self.home())
        self.assertIn("校验通过", self.cli("verify"))

    def test_ignore_placeholder_outline_and_commands_in_examples(self):
        """元数据、注释和空模板不能代替正文。样例中的井号不能建立章节。"""
        self.write("docs/build.md", "---\ntitle: 编译\n---\n# 编译\n<!-- 说明 -->\n- [编译](build.md)\n**TODO**\n")
        self.write("docs/ops.md", "# 部署手册\n```sh\n# 使用说明\nmake install\n```\n")
        result = self.cli("archive", "docs", "--require", "编译,部署,使用说明", "--apply", fail=True)
        self.assertIn("无独立正文 docs/build.md", result)
        self.assertIn("未找到交付内容 编译、使用说明", result)
        self.assertFalse(self.root.exists())

    def test_different_readers_and_process_notes(self):
        """需求、设计、API 和 CLI 手册不应误算为使用说明，草稿和执行结果不能补足正式验收。"""
        self.write("docs/api.md", "# 管理 REST API 使用指南\n请求返回订单列表。\n")
        self.write("docs/cli.md", "# CLI 操作手册\n使用 list 列出订单。\n")
        self.write("docs/design.md", "# 概要设计\n## 部署架构\n分为两个服务。\n## 规则编译\n按需生成。\n")
        self.write("docs/drafts/build.md", "# 编译说明\n运行构建命令。\n")
        self.write("docs/implementation-plan.md", "# 部署实施计划\n下月安装。\n")
        self.write("docs/summary.md", "# 测试结果\n通过 2 项。\n")
        result = self.cli("archive", "docs", "--require", "api,cli,使用说明,部署,编译,测试验收", fail=True)
        self.assertIn("未找到交付内容 使用说明、部署、编译、测试验收", result)
        result = self.cli("archive", "docs/drafts", "--category", "编译", "--require", "编译", fail=True)
        self.assertIn("未找到交付内容 编译", result)
        self.write("docs/tests/acceptance.md", "# 验收方案\n## 步骤\n查询订单。\n## 预期\n显示全部记录。\n")
        self.cli("archive", "docs", "--require", "API,CLI,概要设计,测试验收", "--apply")
        files = library.documents(library.load(self.root))
        self.assertEqual({item["source"] for item in files.values()},
                         {"docs/api.md", "docs/cli.md", "docs/design.md", "docs/tests/acceptance.md"})
        self.assertEqual(self.stored("docs/api.md").parent.name, "04-接口与集成")
        self.assertEqual(self.stored("docs/cli.md").parent.name, "05-部署与运维")

    def test_existing_edition_and_links_cannot_mask_missing_content(self):
        """只统计本次版本，跨版本跳转和本机文件会阻止发布，保留已经可读的版本。"""
        self.write("docs/api.md", "# API 参考\n返回订单列表。\n")
        self.cli("archive", "docs", "--version", "v1", "--require", "API", "--apply")
        before = library.load(self.root)
        name = "docs/guide.md"
        command = ("archive", name, "--version", "v2", "--apply", "--require")
        self.write(name, "# 使用说明\n请查看[接口字段](api.md)。\n")
        self.assertIn("未找到交付内容 API", self.cli(*command, "使用说明,API", fail=True))
        self.assertIn("缺少同版本", self.cli(*command, "使用说明", fail=True))
        self.write(name, "# 使用说明\n请查看[接口字段](file:///work/api.md)。\n")
        self.assertIn("本机文件", self.cli(*command, "使用说明", fail=True))
        self.assertEqual(before, library.load(self.root))
        self.write(name, "# 使用说明\n打开订单页查看订单。[目录](README.md) [记录](todo.md) ![截图](list.png)\n")
        out = self.cli(*command, "使用说明")
        self.assertIn("核对未收录引用", out)
        self.assertIn("核对仓库附件", out)
        self.assertNotIn("(todo.md)", self.stored(name).read_text(encoding="utf-8"))
        self.assertIn("校验通过", self.cli("verify"))

    def test_command_line_product_handbook(self):
        """命令行工具可以用一本手册说明实际操作、参数和验收，不必再写一份用户指南。"""
        self.write("docs/cli.md", "# 计数工具使用说明与 CLI 操作手册\n## CLI 参数与使用说明\n"
                   "执行 count 打印行数。\n## 测试验收\n提交空文件，预期输出 0。\n")
        self.cli("archive", "docs", "--version", "v1", "--require", "使用说明,CLI,测试验收", "--apply")
        self.assertEqual(len(library.documents(library.load(self.root))), 1)
        for role in ("使用说明", "CLI", "测试验收"):
            self.assertIn("| " + role + " |", self.home())

    def test_mixed_versions(self):
        """默认沿用的两个既有版本不能合在一起声称交付完整。"""
        self.write("docs/build.md", "# 编译指南\n运行 make。\n")
        self.write("docs/install.md", "# 安装手册\n运行 install。\n")
        self.cli("archive", "docs/build.md", "--version", "v1", "--apply")
        self.cli("archive", "docs/install.md", "--version", "v2", "--apply")
        before = library.load(self.root)
        self.assertIn("不同版本", self.cli("archive", "docs", "--require", "编译,部署", "--apply", fail=True))
        self.assertEqual(before, library.load(self.root))

    def test_invalid_request(self):
        """输入错误和共享专题都不能触发项目发布。"""
        self.write("docs/cli.md", "# CLI 操作手册\n使用 list 列出订单。\n")
        self.assertIn("交付事项", self.cli("archive", "docs", "--require", "未知", "--apply", fail=True))
        self.assertIn("不能与 --topic", self.cli("archive", "docs", "--require", "CLI", "--topic",
                                               "终端", "--apply", fail=True))
        self.assertFalse(self.root.exists())
