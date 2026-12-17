"""在临时项目验证文档编写技能附带的只读检查。"""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1] / "skills" / "project-docs"
CHECK = SKILL / "scripts" / "check_docs.py"


class ProjectDocsTests(unittest.TestCase):
    """使用真实命令行和独立项目根目录，不读取知识库配置。"""

    def setUp(self):
        """保留一个项目外的同级目录，以验证项目边界。"""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "文档工程"
        self.root.mkdir()

    def write(self, name, body):
        """按给定内容在样例项目准备文本，返回文件路径。"""
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
        return path

    def check(self, *paths, code=0):
        """核对命令退出码并返回输出，超时即为失败。"""
        proc = subprocess.run(
            [sys.executable, "-B", str(CHECK), *paths], cwd=self.root,
            capture_output=True, encoding="utf-8", timeout=5,
        )
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        return proc.stdout + proc.stderr

    def test_standalone_references(self):
        """单独复制技能后所有内部文档链接仍可用。"""
        shutil.copytree(SKILL, self.root / "project-docs")
        self.check("--entry", "project-docs/SKILL.md", "project-docs")

    def test_links_and_headings(self):
        """中文、空格、重名标题、显式锚点、图片和查询参数均可在项目中定位。"""
        self.write("docs/使用 说明.markdown", "# 使用\n## API 接入\n## API 接入\n<a id='x'></a>\n")
        self.write("docs/图(一).svg", "<svg/>")
        page = self.write("README.md", (
            "# 总览\n[继续](#总览)\n[安装](<docs/使用 说明.markdown#api-接入-1>)\n"
            '[`接口`](docs/使用%20说明.markdown?view=plain#x "调用")\n'
            "![截图](docs/图(一).svg)\n"
        ))
        before = page.read_bytes()
        self.assertIn("检查 2 篇文档", self.check(".", "README.md"))
        self.assertEqual(page.read_bytes(), before)

    def test_errors_report_line_and_continue(self):
        """同一文件中缺失的文件、标题和未闭合代码块应分别报告。"""
        self.write("manual.md", "# 使用\n[图](图.svg)\n[旧](#废弃)\n~~~text\n[例](不存在)\n")
        output = self.check("manual.md", code=1)
        self.assertIn("manual.md:2 相对路径不存在 图.svg", output)
        self.assertIn("manual.md:3 未找到对应标题", output)
        self.assertIn("manual.md:4 代码围栏未闭合", output)
        self.assertIn("3 项需要核对", output)

    def test_spaced_section_in_navigation(self):
        """目录误贴带空格的需求标题时明确指向错误行，合法的链接标题及代码示例保持有效。"""
        self.write("spec.md", "# 项目需求\n## 需求 3 Linux 兼容性\n[兼容性](#需求-3-Linux 兼容性)\n")
        self.write("README.md", '[需求](spec.md#需求-3-Linux 兼容性)\n'
                   '[条件](spec.md#需求-3-linux-兼容性 "查看条款")\n')
        out = self.check("--entry", "README.md", "spec.md", code=1)
        self.assertIn("spec.md:3", out)
        self.assertIn("README.md:1", out)
        self.assertIn("2 项需要核对", out)

    def test_skip_examples(self):
        """代码示例、外部链接、站点路由及不完整语法不会当成本地文档。"""
        self.write("guide.md", (
            "# 说明\n`[示例](missing)`\n````md\n```\n[链接](bad)\n````\n"
            "~~~\n[图](bad)\n~~~\n[外部](https://example.org/guide)\n"
            "[路由](/docs/entry)\n[未闭合](" + "x" * 1000 + "\n"
        ))
        self.write(".git/history.md", "[旧](invalid)")
        self.assertIn("检查 1 篇文档", self.check("."))

    def test_project_boundary(self):
        """直接越界和经符号链接越界都无法作为项目内引用。"""
        outside = self.write("../other.md", "# 其他\n")
        (self.root / "alias.md").symlink_to(outside)
        self.write("guide.md", "[外部](../other.md)\n[别名](alias.md#其他)\n[本机](file:///temp)\n")
        output = self.check("guide.md", code=1)
        self.assertEqual(output.count("路径超出当前项目"), 2)
        self.assertIn("本机路径不可移植", output)
        self.check("../other.md", code=2)

    def test_input_errors(self):
        """输入为空、文件缺失或不支持的编码均不能报告检查通过。"""
        self.check(".", code=2)
        self.check("missing.md", code=2)
        (self.root / "broken.md").write_bytes(b"\xff")
        self.check("broken.md", code=2)

    def test_multiple_entries_and_cycles(self):
        """孤立的互引页面不算首页可达。多个入口合并遍历，各循环都能正常结束。"""
        self.write("README.md", "[手册](docs/a.md)\n")
        self.write("docs/a.md", "[首页](../README.md)\n")
        self.write("docs/b.md", "[另册](c.md)\n")
        self.write("docs/c.md", "[入口](b.md)\n")
        self.check("docs")
        output = self.check("--entry", "README.md", "docs", code=1)
        self.assertIn("docs/b.md", output)
        self.assertIn("docs/c.md", output)
        self.assertNotIn("docs/a.md", output)
        self.assertIn("检查 4 篇文档，0 项", self.check(
            "--entry", "README.md", "--entry", "docs/b.md", "docs",
        ))

    def test_reference_links(self):
        """完整、折叠和简写引用可用于导航。目标出错时指向正文的实际使用位置。"""
        self.write("docs/手册 A.md", "## 开始\n")
        self.write("docs/b.md", "# 说明\n")
        self.write("docs/c.md", "# 其他\n")
        self.write("README.md", (
            "[入门][Part   A]、[操作][] 和 [参考]\n\n"
            '[part a]: <docs/手册 A.md#开始> "入口"\n'
            "[操作]: docs/b.md\n[参考]: docs/c.md\n[参考]: 旧版.md\n"
        ))
        self.check("--entry", "README.md", "docs")
        self.write("README.md", "# 首页\n[参考][接口]\n\n[接口]: docs/c.md#旧版\n")
        output = self.check("README.md", code=1)
        self.assertIn("README.md:2 未找到对应标题", output)

    def test_hidden_paths_do_not_count(self):
        """图片、代码和未使用的定义不通向读者可见的正文。"""
        self.write("docs/a.md", "# 正文\n")
        self.write("README.md", (
            "![图](docs/a.md)\n`[示例](docs/a.md)`\n[未用]: docs/a.md\n"
            "```md\n[示例]: docs/a.md\n```\n[查看][示例]\n"
        ))
        output = self.check("--entry", "README.md", "docs", code=1)
        self.assertIn("docs/a.md 从指定入口", output)

    def test_navigate_only_selected_pages(self):
        """未选择的中转文档不隐式加入检查，纳入后能沿有效链接找到末页。"""
        self.write("index.md", "[分册](guide.md)\n")
        self.write("guide.md", "[使用](docs/usage.md)\n")
        self.write("docs/usage.md", "# 使用\n")
        self.check("--entry", "index.md", "docs", code=1)
        self.check("--entry", "index.md", "guide.md", "docs")

    def test_commented_navigation(self):
        """注释掉的导航不算入口，注释结束后的有效链接仍能到达。"""
        self.write("manual.md", "# 手册\n")
        self.write("README.md", (
            "# 首页\n<!-- [手册](manual.md) -->\n"
            "<!-- 暂停使用\n```text\n[入口](manual.md)\n-->\n"
        ))
        self.assertIn("manual.md 从指定入口", self.check("--entry", "README.md", ".", code=1))
        self.write("README.md", "`<!--`\n<!-- 旧入口\n-->[手册](manual.md)\n")
        self.check("--entry", "README.md", ".")

    def test_invalid_entries(self):
        """不存在的入口、目录、项目外文件和非 Markdown 文件不能作为导航起点。"""
        self.write("docs/guide.md", "# 使用\n")
        self.write("../outside.md", "# 外部\n")
        self.write("docs/source.py", "")
        for path in ("unknown.md", "docs", "../outside.md", "docs/source.py"):
            with self.subTest(path=path):
                self.check("--entry", path, "docs", code=2)
