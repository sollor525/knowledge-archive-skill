#!/usr/bin/env python3
"""只读核对 Markdown 链接、常见标题锚点和代码围栏，可从指定入口检查导航。"""

import argparse
import re
import sys
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote


SUFFIXES = {".md", ".markdown"}
FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})(.*)$")
# 只识别独占一行的定义，后置定义同样可以供前文使用。
DESTINATION = (
    r"(?:<(?P<bracket>[^>]+)>|(?P<path>(?:[^\s()]|\([^()\n]*\))+))"
    r"""(?:\s+(?:"[^"]*"|'[^']*'))?"""
)
DEFINITION = re.compile(r"^ {0,3}\[(?P<label>[^\[\]]+)\]:\s*" + DESTINATION + r"\s*$")
# 代码片段先于链接识别。图片也检查路径，但不视为指向文档的导航。
CODE = r"(?P<code>(?P<ticks>\x60+).*?(?P=ticks))"
COMMENT = re.compile(CODE + r"|<!--.*?(?:-->|$)")
# 正常链接和可选标题优先。误贴含空格的小节名也交给锚点检查，避免整条目录项被漏掉。
SPACED_SECTION = r"""(?P<spaced>[^\s()<>#]*#[^\s()<>]+(?:[ \t]+[^\s()<>"']+)+)"""
INLINE = re.compile(
    CODE + r"|"
    r"(?<![\\!])(?P<image>!?)\[(?P<text>[^\[\]\n]*)\]"
    r"(?:\(\s*(?:" + DESTINATION + "|" + SPACED_SECTION + r")\s*\)|\[(?P<reference>[^\[\]]*)\]|(?![\[(]))"
)
ANCHOR = re.compile(r"""<(?:a|span)\s+[^>]*?(?:id|name)=["']([^"']+)["']""", re.I)


def local(root, path):
    """解析文件实际位置，拒绝通过上级目录或符号链接读取项目外部内容。"""
    resolved = path.resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        raise ValueError("路径超出当前项目，请在项目根运行或改用项目内路径") from None
    return resolved


def documents(root, paths):
    """只展开指定目录内的 Markdown，跳过隐藏目录和目录内的符号链接。"""
    files = set()
    for name in paths:
        path = local(root, Path(name))
        if path.is_dir():
            for item in path.rglob("*"):
                if any(part.startswith(".") for part in item.relative_to(path).parts):
                    continue
                if item.suffix.lower() in SUFFIXES and not item.is_symlink() and item.is_file():
                    files.add(local(root, item))
        elif path.is_file() and path.suffix.lower() in SUFFIXES:
            files.add(path)
        else:
            raise ValueError(f"文档不存在或格式不支持 {name}")
    if not files:
        raise ValueError("选定范围没有 Markdown 文档")
    return sorted(files)


def label(text):
    """按 Markdown 引用标签规则合并空白，忽略大小写。"""
    return " ".join(text.casefold().split())


def visible_text(line, in_comment):
    """去掉 HTML 注释并延续跨行状态，保留行内代码中的注释示例。"""
    if in_comment:
        _, end, line = line.partition("-->")
        if not end:
            return "", True
    if "<!--" not in line:
        return line, False
    start = 0
    visible = []
    for match in COMMENT.finditer(line):
        if match["code"]:
            continue
        visible.append(line[start:match.start()])
        start = match.end()
        if not match[0].endswith("-->"):
            return "".join(visible), True
    return "".join(visible) + line[start:], False


@lru_cache(maxsize=256)
def scan(path):
    """收集锚点、已定义的链接和未闭合围栏起始行。缓存本轮常用文档。"""
    anchors = set()
    tokens = []
    definitions = {}
    fence = ""
    in_comment = False
    start = 0
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        # 围栏里的注释示例不能影响正文，注释里的围栏也不能遮住后续文档。
        if not fence:
            line, in_comment = visible_text(line, in_comment)
        marker = FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence, start = "", 0
            continue
        if marker:
            fence, start = marker[1], number
            continue

        definition = DEFINITION.match(line)
        if definition:
            definitions.setdefault(label(definition["label"]), definition["bracket"] or definition["path"])
            continue

        # 与常见 Markdown 阅读器一致，重复标题从第二个开始追加连字符和序号。
        heading = re.match(r"^ {0,3}#{1,6}\s+(.+)", line)
        if heading:
            title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading[1])
            slug = re.sub(r"[^\w -]", "", title.casefold()).strip().replace(" ", "-")
            key, index = slug, 0
            while key in anchors:
                index += 1
                key = f"{slug}-{index}"
            if key:
                anchors.add(key)
        for part in INLINE.finditer(line):
            if not part["code"]:
                target = part["bracket"] or part["path"] or part["spaced"]
                key = label(part["reference"] or part["text"]) if not target else ""
                tokens.append((number, target, key, bool(part["image"])))
        anchors.update(ANCHOR.findall(INLINE.sub("", line)))

    # 无定义的方括号也可能是普通正文。只解析存在定义的引用，避免把它们误判为路径。
    links = []
    for number, target, key, image in tokens:
        link = target or definitions.get(key)
        if link:
            links.append((number, link, image))
    return anchors, links, start


def destination(root, page, link):
    """返回合法的本地目标，网络地址和站点路由返回空。路径或锚点有误则给出原因。"""
    if re.match(r"^(?:file:|[A-Za-z]:[/\\])", link, re.I):
        raise ValueError("本机路径不可移植")
    if re.match(r"^(?:[a-z][a-z0-9.+-]*:|/)", link, re.I):
        return None
    name, _, fragment = link.partition("#")
    name = unquote(name.partition("?")[0])
    target = local(root, page.parent / name) if name else page
    if not target.exists():
        raise ValueError("相对路径不存在")
    if fragment and target.is_file() and target.suffix.lower() in SUFFIXES:
        if unquote(fragment) not in scan(target)[0]:
            raise ValueError("未找到对应标题或锚点，请核对阅读器规则")
    return target


def check(root, page, graph):
    """报告源文件和行号，记录选定文档之间的有效跳转。单个链接异常不终止检查。"""
    _, links, start = scan(page)
    name = page.relative_to(root)
    errors = 0
    if start:
        print(f"{name}:{start} 代码围栏未闭合")
        errors += 1
    for number, link, image in links:
        try:
            target = destination(root, page, link)
            if not image and target in graph:
                graph[page].add(target)
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"{name}:{number} {exc} {link}")
            errors += 1
    return errors


def unreachable(graph, entries):
    """从全部入口沿有效链接遍历，返回无法到达的页面，循环互引只访问一次。"""
    visited = set(entries)
    pending = list(entries)
    while pending:
        page = pending.pop()
        for target in graph[page] - visited:
            visited.add(target)
            pending.append(target)
    return sorted(graph.keys() - visited)


def main():
    """当前目录作为项目根。通过返回 0，有待核对项返回 1，输入或读取错误返回 2。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entry", action="append", default=[], metavar="首页",
                        help="指定 Markdown 入口，可重复。只沿入口与选定范围内的文档检查导航")
    parser.add_argument("paths", nargs="+", metavar="文档或目录")
    args = parser.parse_args()
    root = Path.cwd()
    try:
        entries = {local(root, Path(name)) for name in args.entry}
        for page in entries:
            if not page.is_file() or page.suffix.lower() not in SUFFIXES:
                raise ValueError(f"导航入口必须是 Markdown 文件 {page.relative_to(root)}")
        files = sorted(set(documents(root, args.paths)) | entries)
        graph = {page: set() for page in files} if entries else {}
        count = sum(check(root, path, graph) for path in files)
        if entries:
            for page in unreachable(graph, entries):
                print(f"{page.relative_to(root)} 从指定入口沿选定文档的链接无法到达")
                count += 1
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"无法完成检查 {exc}", file=sys.stderr)
        return 2
    print(f"检查 {len(files)} 篇文档，{count} 项需要核对")
    return int(count > 0)


if __name__ == "__main__":
    sys.exit(main())
