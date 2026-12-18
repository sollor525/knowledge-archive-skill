"""把项目源路径转换成按阅读用途组织的 Markdown 目录和链接。"""

import posixpath
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import PurePosixPath
from urllib.parse import quote, unquote

from categories import (DESIGN, FOLDERS, PROCESS, REQUIREMENTS, WHITEPAPER, design_kind, excluded,
                        research_document, words)
from sources import component, digest, relative


HOME = "00-知识索引.md"
PROJECT = "00-项目索引.md"
TOPIC = "00-专题索引.md"
CONTENTS = "00-目录.md"
VERSIONS = "版本参考"


def label(value):
    """把标题转换为可在 Windows 使用的短文件名，保留可读的中文与专有名词。"""
    text = re.sub(r"[\x00-\x1f\x60*#\[\]^]", "", value)
    text = text.translate(str.maketrans('/\\:<>|?"', '／＼：＜＞｜？＂'))
    text = " ".join(text.split())[:70].strip(" .")
    try:
        return component(text)
    except ValueError:
        return "文档" + (f" {text}" if text else "")


def scope(info):
    """返回资料所属的项目或共享专题目录。"""
    if info["topic"]:
        return "技术知识/" + component(info["topic"])
    return "项目/" + component(info["project"])


def display(info):
    """优先使用一级标题，缺少标题的 README 以所在目录命名。"""
    title = info["title"].strip()
    if title.casefold() in ("readme", "readme.md", "readme.markdown"):
        folder = PurePosixPath(info["source"]).parent.name
        return {"modules": "模块导读", "docs": "文档导读"}.get(folder, (folder or info["project"]) + " 导读")
    return " ".join(title.split())


def section(info):
    """项目路径只取自五类目录，历史版本放在对应栏目下。"""
    return FOLDERS[info["category"]]


def pairs(files):
    """仅配对同项目、同版本、目录结构与文件名对应的需求和设计。"""
    lookup = defaultdict(dict)
    for key, info in files.items():
        if info["topic"]:
            continue
        match = re.fullmatch(r"(.*?)(?:^|/)(requirements?|designs?|需求|设计)/(.+)", info["source"], re.I)
        if not match:
            continue
        prefix, kind, file = match.groups()
        side = "需求" if kind.casefold().startswith("require") or kind == "需求" else "设计"
        if info["category"] != (REQUIREMENTS if side == "需求" else DESIGN):
            continue
        # 同栏目的客户白皮书和立项研究不是模块需求，不能因文件同名自动附上开发设计。
        if side == "需求" and (WHITEPAPER.search(words(info["title"] + " " + PurePosixPath(file).stem))
                              or research_document(info["source"], info["title"])):
            continue
        stem = PurePosixPath(file).with_suffix("").as_posix()
        pair = (info["project"], info["version"], prefix, stem)
        lookup[pair].setdefault(side, []).append(key)
    result = {}
    seen = set()
    for _, options in sorted(lookup.items()):
        # 一侧多份同名原件时不猜测对应关系，仍可分别阅读。
        if len(options) != 2 or any(len(keys) != 1 for keys in options.values()):
            continue
        sides = {name: keys[0] for name, keys in options.items()}
        title = display(files[sides["需求"]])
        module = re.split(r"\s*(?:[·｜|—]|[- ]+需求|[：:]需求)", title, 1)[0].strip()
        if module in ("需求", "Requirements", ""):
            module = PurePosixPath(files[sides["需求"]]["source"]).stem
        req = files[sides["需求"]]
        group = (req["project"], req["version"])
        if (group, label(module).casefold()) in seen:
            module = label(module)[:48] + "（" + PurePosixPath(req["source"]).stem[:16] + "）"
        if (group, label(module).casefold()) in seen:
            module = label(module)[:55] + "（" + digest(sides["需求"].encode())[:8] + "）"
        seen.add((group, label(module).casefold()))
        for side, key in sides.items():
            result[key] = (label(module), side)
    return result


def arrange(files, preferred):
    """按标题分配阅读路径。版本优先级只适用于同一源路径，不丢弃其他版本。"""
    primary = {(v["project"], v["source"]) for v in files.values()
               if not v["topic"] and v["version"] == preferred.get(v["project"])}
    history = {key for key, item in files.items() if not item["topic"]
               and (item["project"], item["source"]) in primary
               and item["version"] != preferred[item["project"]]}
    paired = pairs({key: value for key, value in files.items() if key not in history})
    candidates = {}
    for key, info in sorted(files.items()):
        root = scope(info)
        title = label(display(info))
        info.pop("module", None)
        info.pop("side", None)
        if not info["topic"]:
            group = section(info)
            if key in paired:
                info["module"], info["side"] = paired[key]
            if key in history:
                group += "/" + VERSIONS + "/" + component(info["version"])
            if info["category"] == DESIGN:
                group += "/" + design_kind(info)
            root += "/" + group
        candidates[key] = root + "/" + title

    # 标题冲突时依次补充版本和来源标识，不能按迭代顺序静默覆盖同名文章。
    for extra in ("version", "source", "key"):
        counts = Counter(unicodedata.normalize("NFC", path).casefold() for path in candidates.values())
        for key, path in candidates.items():
            if counts[unicodedata.normalize("NFC", path).casefold()] > 1:
                suffix = {"version": files[key]["version"],
                          "source": PurePosixPath(files[key]["source"]).stem,
                          "key": digest(key.encode())[:8]}[extra]
                parent, stem = path.rsplit("/", 1)
                candidates[key] = parent + "/" + label(stem)[:45] + "（" + label(suffix)[:25] + "）"
    for key, path in candidates.items():
        if path.split("/")[-1] + ".md" in (CONTENTS, PROJECT, TOPIC):
            path += "（正文）"
        files[key]["path"] = relative(path + ".md")


def escape(value):
    """避免文档标题中的 Markdown 符号改变表格和导航。"""
    plain = " ".join(value.split()).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\\[\]*_~\x60|])", r"\\\1", plain)


def url(path):
    """在 Markdown 目标中转义空白、括号和片段符，中文保持可读。"""
    return re.sub(r"[\s()\[\]#%?<>|]", lambda match: quote(match.group(0)), path)


def link(name, target, page):
    """生成从当前笔记出发的相对链接，兼容按文件夹打开的 Markdown 阅读器。"""
    path = posixpath.relpath(target, posixpath.dirname(page) or ".")
    return "[" + escape(name) + "](" + url(path) + ")"


def landing(info):
    """返回对应的项目首页或专题首页。"""
    return scope(info) + "/" + (TOPIC if info["topic"] else PROJECT)


def category_page(info):
    """返回最近的阅读目录，模块和历史版本共用所属栏目目录。"""
    if info["topic"]:
        return landing(info)
    return scope(info) + "/" + info["path"].split("/")[2] + "/" + CONTENTS


def page_bytes(title, tag, lines):
    """生成带标签的短导航页。元数据只保留阅读需要的部分。"""
    header = ["---", f"tags: [knowledge/{tag}]", "---", "", "# " + escape(title), ""]
    return ("\n".join(header + lines).rstrip() + "\n").encode()


def reading_order(item):
    """总览按需求、架构、设计和限制排序，同组手册保留标题中的章节顺序。"""
    order = ("readme", "requirements", "architecture", "design", "performance", "known_limitations")
    stem = PurePosixPath(item["source"]).stem.casefold()
    priority = order.index(stem) if stem in order else len(order)
    return priority, display(item).casefold(), item["source"]


def document_list(rows, page, level="##"):
    """一组笔记共有的版本仅标一次，混合来源按版本分段。"""
    sections = defaultdict(list)
    for info in rows:
        sections[info["version"]].append(info)
    lines = []
    for version, group in sorted(sections.items()):
        lines.extend([level + " " + escape(version), ""])
        for info in sorted(group, key=reading_order):
            lines.append("- " + link(display(info), info["path"], page))
        lines.append("")
    return lines


def category_index(folder, group, rows):
    """按用途列出当前版本和历史版本。设计目录再按概要、详细、模块分组。"""
    page = folder + "/" + group + "/" + CONTENTS
    project = rows[0]["project"]
    lines = [link("返回 " + project, folder + "/" + PROJECT, page), ""]
    current, history = [], []
    for item in rows:
        if "/" + VERSIONS + "/" in item["path"]:
            history.append(item)
        else:
            current.append(item)
    if group == FOLDERS[DESIGN]:
        for kind in ("概要设计", "详细设计", "模块设计"):
            notes = [v for v in current if design_kind(v) == kind]
            if notes:
                lines.extend(["## " + kind, ""])
                lines.extend(document_list(notes, page, "###"))
    else:
        lines.extend(document_list(current, page))
    if history:
        lines.extend(["## 版本参考", ""])
        lines.extend(document_list(history, page, "###"))
    return page, page_bytes(project + " · " + group.split("-", 1)[1], "directory", lines)


def paired_links(rows, page):
    """在项目首页并列链接同版需求和设计，正文各自只保存一份。"""
    modules = defaultdict(dict)
    for item in rows:
        if "module" in item:
            modules[item["version"], item["module"]][item["side"]] = item["path"]
    if not modules:
        return []
    lines = ["## 模块需求与设计对照", "", "| 模块 | 版本 | 需求 | 设计 |", "| --- | --- | --- | --- |"]
    for (version, name), sides in sorted(modules.items()):
        req = link("需求", sides["需求"], page)
        design = link("设计", sides["设计"], page)
        lines.append(f"| {escape(name)} | {escape(version)} | {req} | {design} |")
    return lines + [""]


def delivery_links(rows, page):
    """按版本给出已核对的交付入口。多份手册共同说明同一事项时链接到各自的正文。"""
    by_version = defaultdict(lambda: defaultdict(list))
    for item in sorted(rows, key=reading_order):
        if "/" + VERSIONS + "/" in item["path"]:
            continue
        for name in item.get("delivery", []):
            by_version[item["version"]][name].append(item)
    if not by_version:
        return []
    lines = ["## 按任务查阅", ""]
    # 先列产品和使用入口，再列交付与研发参考，避免按字符排序时 CLI 总排在最前面。
    order = {name: index for index, name in enumerate(
        ("白皮书", "需求", "立项研究", "用户手册", "使用说明", "部署", "维护", "CLI", "API", "编译", "打包",
         "概要设计", "详细设计", "模块设计", "测试验收"))}
    for version, topics in sorted(by_version.items()):
        lines.extend(["### " + escape(version), "", "| 查阅内容 | 文档 |", "| --- | --- |"])
        for name in sorted(topics, key=lambda key: (order.get(key, len(order)), key)):
            docs = topics[name]
            links = " · ".join(link(display(doc), doc["path"], page) for doc in docs)
            lines.append(f"| {escape(name)} | {links} |")
        lines.append("")
    return lines


def indexes(files):
    """生成首页、项目页与分栏导航。主入口只展示栏目，不逐条列出全库原件。"""
    if not files:
        return {}
    grouped = defaultdict(list)
    for row in files.values():
        grouped[scope(row)].append(row)
    result = {}
    home = []
    for kind in ("项目", "技术知识"):
        groups = sorted((k, v) for k, v in grouped.items() if k.startswith(kind + "/"))
        if not groups:
            continue
        home.extend(["## " + kind, ""])
        for folder, rows in groups:
            name = folder.split("/", 1)[1]
            page = landing(rows[0])
            lines = [link("返回知识索引", HOME, page), ""]
            if kind == "项目":
                buckets = defaultdict(list)
                for row in rows:
                    buckets[row["path"].split("/")[2]].append(row)
                # 让总览、配置和接口的常用入口可以直接打开，避免重复翻目录。
                entry_names = ("requirements", "architecture", "design", "configuration", "cli", "api")
                entrypoints = {PurePosixPath(i["source"]).stem.casefold(): i for i in rows
                               if "/" + VERSIONS + "/" not in i["path"]}
                links = [link(display(entrypoints[stem]), entrypoints[stem]["path"], page)
                         for stem in entry_names if stem in entrypoints and not entrypoints[stem].get("delivery")]
                lines.extend(delivery_links(rows, page))
                if links:
                    lines.extend(["## 常用文档", "", " · ".join(links), ""])
                lines.extend(["## 阅读目录", "", "| 栏目 | 内容 |", "| --- | --- |"])
                shortcuts = []
                for group, items in sorted(buckets.items()):
                    title = group.split("-", 1)[1]
                    path, body = category_index(folder, group, items)
                    result[path] = body
                    lines.append(f"| {link(title, path, page)} | {len(items)} 篇 |")
                    shortcuts.append(link(title, path, HOME))
                lines.append("")
                lines.extend(paired_links(rows, page))
                home.append(f"- **{link(name, page, HOME)}**" + ("　" + " · ".join(shortcuts) if shortcuts else ""))
                related = sorted({(v["topic"], landing(v)) for v in files.values()
                                  if v["project"] == name and v["topic"]})
            else:
                lines.extend(document_list(rows, page))
                note = link(display(rows[0]), rows[0]["path"], HOME) if len(rows) == 1 else f"{len(rows)} 篇"
                home.append(f"- **{link(name, page, HOME)}**　{note}")
                related = sorted({(v["project"], "项目/" + v["project"] + "/" + PROJECT)
                                  for v in rows if "项目/" + v["project"] in grouped})
            if related:
                lines.extend(["## 关联资料", ""])
                lines.extend("- " + link(n, dest, page) for n, dest in related)
            result[page] = page_bytes(name, "project" if kind == "项目" else "topic", lines)
        home.append("")
    result[HOME] = page_bytes("知识索引", "index", home)
    return result


# 匹配 Markdown 行内链接。行内代码、围栏代码及外部网址都保留原文。
INLINE = re.compile(
    r"(?P<code>(?P<ticks>\x60+).*?(?P=ticks))|"
    r"(?P<image>!?)\[(?P<text>[^\]\n]*)\]\((?P<dest>(?:[^()\n]|\([^()\n]*\))+)\)"
)
FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})")


def anchor(text):
    """用常见的 Markdown 标题锚点规则只判断小节是否存在。"""
    return re.sub(r"[^\w -]", "", unquote(text).casefold().strip()).replace(" ", "-")


def references(files, bodies):
    """按所属范围、源路径和版本定位目标，专题和项目之间不自动跨库匹配。"""
    targets = defaultdict(dict)
    headings = {}
    paired = defaultdict(dict)
    for key, item in files.items():
        if "module" in item:
            paired[item["project"], item["version"], item["module"]][item["side"]] = item["path"]
        headings[item["path"]] = {anchor(h) for h in re.findall(
            r"^#{1,6} +(.+)$", bodies[key].decode("utf-8-sig"), re.M
        )}
        source = (item["project"], item["topic"], item["source"])
        targets[source][item["version"]] = item["path"]
    return targets, headings, paired


def convert_link(match, info, targets, checked=False):
    """重定位文档链接。未入库的附件与代码只保留可见文字，避免产生失效入口。"""
    token = match[0]
    if match["code"]:
        return token
    dest = match["dest"].strip()
    if checked and re.match(r"^(?:file:|[a-z]:[/\\])", dest.strip("<>"), re.I):
        raise ValueError(f'{info["source"]} 引用了本机文件，请改用读者可访问的说明')
    if re.match(r"^(?:[a-z][a-z0-9+.-]*:|#|//)", dest, re.I):
        return token
    name, sep, fragment = dest.partition("#")
    target = unquote(name.strip("<>"))
    original = posixpath.normpath(posixpath.join(posixpath.dirname(info["source"]), target))
    documents, headings, _ = targets
    versions = documents.get((info["project"], info["topic"], original), {})
    resolved = versions.get(info["version"])
    if checked and not resolved:
        # 项目原有的目录和过程记录可能不会入库。提醒检查必要信息，避免为了链接而引入杂项。
        path = PurePosixPath(target)
        if path.suffix.lower() in {".md", ".markdown"}:
            if path.stem.lower() in {"readme", "index"} or excluded(original) or PROCESS.search(words(original)):
                print("核对未收录引用", info["source"], target)
            else:
                raise ValueError(f'{info["source"]} 缺少同版本的文档 {original}，请补齐或在正文中说明必要信息')
        else:
            print("核对仓库附件", info["source"], target)
    if not resolved and "delivery" not in info:
        # 工作区总览可以指向主读版本，多个同名候选无法消歧时保留原文标签。
        active = [path for path in versions.values() if "/" + VERSIONS + "/" not in path]
        if len(active) == 1:
            resolved = active[0]
    if not resolved:
        return match["text"] or PurePosixPath(target).name
    if fragment and anchor(fragment) not in headings[resolved]:
        if checked:
            print("核对章节", info["source"], original, fragment)
        sep, fragment = "", ""
    rel = posixpath.relpath(resolved, posixpath.dirname(info["path"]))
    return match["image"] + "[" + match["text"] + "](" + url(rel) + sep + fragment + ")"


def render(info, body, targets, checked=False):
    """生成阅读副本并记录可逆的链接改动。后续可重排目录，read 仍能按源行号定位。"""
    text = body.decode("utf-8")
    edits = []
    chunks = []
    offset = 0
    fence = ""
    for line in text.splitlines(keepends=True):
        marker = FENCE.match(line)
        if marker:
            if not fence:
                fence = marker[1]
            elif marker[1].startswith(fence) and not line[marker.end():].strip():
                fence = ""
        if marker or fence or line.startswith(("    ", "\t")):
            chunks.append(line)
            offset += len(line)
            continue
        start = 0
        for match in INLINE.finditer(line):
            replacement = convert_link(match, info, targets, checked)
            if replacement == match[0]:
                continue
            prefix = line[start:match.start()]
            chunks.extend([prefix, replacement])
            offset += len(prefix)
            edits.append([offset, len(replacement), match[0]])
            offset += len(replacement)
            start = match.end()
        chunks.append(line[start:])
        offset += len(line) - start

    # 导航只附在正文末尾，避免影响原行号、YAML 头和代码样例。
    if not fence:
        home = landing(info)
        section_path = category_page(info)
        nav = []
        if "module" in info:
            other = "设计" if info["side"] == "需求" else "需求"
            pair = targets[2][info["project"], info["version"], info["module"]]
            nav.append(link("查看" + other, pair[other], info["path"]))
        nav.append(link("返回目录", section_path, info["path"]))
        if home != section_path:
            nav.append(link("项目首页", home, info["path"]))
        nav.append(escape(info["version"]))
        footer = "\n\n---\n\n" + " · ".join(nav) + "\n"
        edits.append([offset, len(footer), ""])
        chunks.append(footer)
    result = "".join(chunks).encode()
    info["edits"] = edits
    info["saved"] = digest(result)
    return result


def original(info, body):
    """还原归档前的字节并核对摘要，拒绝损坏的偏移或人为修改过的正文。"""
    if digest(body) != info.get("saved", info["sha256"]):
        raise ValueError(f'库内有手工内容或修改，请先保留批注并核对 {info.get("path", info["source"])}')
    if "edits" not in info:
        return body
    text = body.decode("utf-8")
    chunks = []
    cursor = 0
    for edit in info["edits"]:
        if not isinstance(edit, list) or len(edit) != 3:
            raise ValueError("阅读副本链接记录无效")
        pos, length, raw = edit
        if (not isinstance(pos, int) or not isinstance(length, int) or not isinstance(raw, str)
                or pos < cursor or length < 0 or pos + length > len(text)):
            raise ValueError("阅读副本链接位置无效")
        chunks.extend([text[cursor:pos], raw])
        cursor = pos + length
    chunks.append(text[cursor:])
    result = "".join(chunks).encode()
    if digest(result) != info["sha256"]:
        raise ValueError(f'无法还原源文档 {info["source"]}')
    return result
