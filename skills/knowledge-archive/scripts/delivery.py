"""检查本次交付选中的项目原文。只报告可核对的结构线索，不代替代码和实测核验。"""

import re
from collections import defaultdict
from pathlib import PurePosixPath

import reading
from categories import (ACCEPTANCE, API, CLI, DESIGN, INTEGRATION, OPERATIONS, PLAN, REQUIREMENTS, USAGE,
                        WHITEPAPER, design_kind, words)


# 同一份正式手册可以覆盖多个事项，不要求每项独立成篇。只把明确的标题当作覆盖线索。
TOPICS = {
    "白皮书": WHITEPAPER,
    "需求": re.compile(r"需求(?:说明|文档|规格)|产品需求|功能需求|业务需求|^需求$|(?<![a-z])requirements?(?![a-z])"),
    "概要设计": re.compile(r"概要设计|总体设计|架构|(?<![a-z])(?:architecture|hld|high level design)(?![a-z])"),
    "详细设计": re.compile(r"详细设计|(?<![a-z])(?:lld|detailed design)(?![a-z])"),
    "模块设计": re.compile(r"模块设计|模块功能设计|module design"),
    "编译": re.compile(r"编译|构建|(?<![a-z])(?:build|compiling|compilation)(?![a-z])"),
    "打包": re.compile(r"打包|封装发行|制品生成|(?<![a-z])packaging(?![a-z])"),
    "部署": re.compile(r"部署|安装|(?<![a-z])(?:deploy(?:ment)?|install(?:ation)?)(?![a-z])"),
    "维护": re.compile(r"维护|运维|排障|故障处理|升级与回退|(?<![a-z])(?:operations?|maintenance|runbook)(?![a-z])"),
    "使用说明": USAGE,
    "API": re.compile(r"(?<![a-z])(?:apis?|openapi|binapi|govpp|rest)(?![a-z])|接口(?:文档|参考|说明|规范|调用)"),
    "CLI": CLI,
    "测试验收": re.compile(PLAN.pattern + r"|测试验收$"),
}
PLACEHOLDER = re.compile(r"^(?:待(?:补充|补齐|编写|完善|确认|定|写)|暂无内容|TODO|TBD|FIXME|WIP|待续)[。.!！…\s]*$", re.I)


def required(value):
    """解析此次适用的交付事项。拼写错误直接报错，防止漏检。"""
    choices = {key.casefold(): key for key in TOPICS}
    choices.update({"需求文档": "需求", "运维": "维护", "用户手册": "使用说明", "验收": "测试验收"})
    names = [word.strip().casefold() for word in re.split("[,，]", value)]
    if not all(name in choices for name in names):
        raise ValueError("请用逗号列出交付事项，可选 " + "、".join(TOPICS))
    return list(dict.fromkeys(choices[name] for name in names))


def evidence(info, body):
    """按标题层级检测有正文的章节。排除元数据、空节、占位文字和只有链接的列表。"""
    text = body.decode("utf-8-sig")
    text = re.sub(r"\A---[ \t]*\r?\n.*?\n(?:---|\.\.\.)[ \t]*\r?\n", "", text, count=1, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    document = words(info["title"] + " " + PurePosixPath(info["source"]).stem)
    headings = {}
    covered = set()
    declared = set()
    fence = ""
    for line in text.splitlines():
        marker = reading.FENCE.match(line)
        if marker:
            if not fence:
                fence = marker[1]
            elif marker[1].startswith(fence) and not line[marker.end():].strip():
                fence = ""
            continue
        heading = None if fence else re.match(r"^ {0,3}(#{1,6})\s+(.+)", line)
        if heading:
            level = len(heading[1])
            headings = {n: title for n, title in headings.items() if n < level}
            headings[level] = words(heading[2])
            if level > 1:
                declared.add(headings[level])
            continue
        # 保留命令、参数和表格中的实际内容。代码块中的伪标题不会产生新的覆盖项。
        plain = reading.INLINE.sub(lambda m: m[0] if m["code"] else "", line)
        plain = plain.strip(" \t-*`#|:>_")
        if not re.search(r"\w", plain) or PLACEHOLDER.fullmatch(plain):
            continue
        covered.add(document)
        covered.update(headings.values())
    if not covered:
        return set(), False

    # API 示例、CLI 参考和产品操作手册的读者不同。不能用“API 使用指南”充当用户手册。
    topics = set()
    for name, pattern in TOPICS.items():
        # 需求和设计常提到“部署架构”“规则编译”，这些章节不能替代实际操作手册。
        if name in {"编译", "打包", "部署", "维护", "使用说明", "CLI"} and info["category"] != OPERATIONS:
            continue
        if name == "API" and info["category"] not in {INTEGRATION, OPERATIONS}:
            continue
        if name == "测试验收" and info["category"] not in {ACCEPTANCE, OPERATIONS}:
            continue
        for heading in covered:
            if not pattern.search(heading):
                continue
            if name == "使用说明":
                # 命令行可能就是产品唯一入口。允许独立的使用说明章节，纯命令参考仍只计 CLI。
                if API.search(heading) or (CLI.search(heading) and not re.search(
                        r"使用说明|用户(?:手册|指南)|快速(?:上手|入门)|user (?:manual|guide)|getting started", heading)):
                    continue
            topics.add(name)
            break
    if info["category"] == DESIGN and "modules" in PurePosixPath(info["source"]).parts:
        topics.add(design_kind(info))
    elif info["category"] == REQUIREMENTS and not info.get("override") and "白皮书" not in topics:
        topics.add("需求")
    elif info["category"] == ACCEPTANCE:
        topics.add("测试验收")

    # 合订手册的总标题可能提及全部事项。若明确列出了专节，至少一个对应章节要有正文。
    for name in topics.copy():
        named = {header for header in declared if TOPICS[name].search(header)}
        if named and not named.intersection(covered):
            topics.remove(name)
    return topics, True


def check(incoming, wanted):
    """只按本次选中的同版原文统计。缺项或空文档时阻止整批写入，并给出可补写的事项。"""
    matches = defaultdict(list)
    versions = set()
    empty = []
    for info, body in incoming.values():
        if info["topic"]:
            continue
        versions.add(info["version"])
        topics, written = evidence(info, body)
        # 首页只列入本次明确核对的事项，其他候选仍可从分类目录访问。
        info["delivery"] = sorted(topics.intersection(wanted))
        if not written:
            empty.append(info["source"])
        for key in topics:
            matches[key].append(info["source"])
    if len(versions) > 1:
        raise ValueError("不同版本不能拼成完整交付。请分批检查，同一工作区的新旧文件可明确指定 --version")
    for key in wanted:
        if matches[key]:
            print("待核实", key, "、".join(sorted(matches[key])))
    missing = [key for key in wanted if not matches[key]]
    errors = []
    if empty:
        errors.append("无独立正文 " + "、".join(sorted(empty)))
    if missing:
        errors.append("未找到交付内容 " + "、".join(missing))
    if errors:
        raise ValueError("。".join(errors) + "。请先在源项目补齐并核实，再按同一范围预览")
