"""检查本次交付选中的项目原文。只报告可核对的结构线索，不代替代码和实测核验。"""

import re
from collections import defaultdict
from pathlib import PurePosixPath

import reading
from categories import (ACCEPTANCE, API, CLI, DESIGN, INTEGRATION, MANUAL, OPERATIONS, PLAN, REQUIREMENTS,
                        RESEARCH, USAGE, WHITEPAPER, design_kind, research_document, words)


# 编译、部署等可合订。产品资料按读者分开，内部研究仅在明确选中时检查。
PRODUCT_PAGES = {"白皮书", "需求", "立项研究"}
TOPICS = {
    "白皮书": WHITEPAPER,
    "立项研究": RESEARCH,
    "需求": re.compile(r"需求(?:说明|文档|规格)|(?:项目|产品)需求|产品规格|(?:^|[与及和、])需求$|"
                     r"(?<![a-z])(?:requirements?|prd|srs)(?![a-z])"),
    "用户手册": MANUAL,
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
# 只判断手册是否提供设置与查看的线索。逐项用途、默认值和实际操作仍要比对交付版本。
MANUAL_CHECKS = (
    re.compile(r"配置|设置|参数|选项|偏好|(?<![a-z])(?:config[a-z]*|settings?|options?|parameters?)(?![a-z])", re.I),
    re.compile(r"查看|查询|读回|状态|结果|显示|核对|(?<![a-z])(?:view|check|show|inspect|status|results?|verify)(?![a-z])", re.I),
)
# 单独转引其他规格的句子没有给出需求内容，不能与正文混为一谈。
SPEC_POINTER = re.compile(r"^(?:(?:需求)?编号\s*)?(?:沿用|详见|参见|见)\s*(?:原有|原)?(?:项目|产品)需求[^。！？]*[。！]?$")
PLACEHOLDER = re.compile(r"^(?:待(?:补充|补齐|编写|完善|确认|定|写)|暂无内容|TODO|TBD|FIXME|WIP|待续)[。.!！…\s]*$", re.I)


def required(value):
    """解析此次适用的交付事项。拼写错误直接报错，防止漏检。"""
    choices = {key.casefold(): key for key in TOPICS}
    choices.update({"需求文档": "需求", "项目需求": "需求", "产品需求": "需求", "需求规格": "需求", "产品需求规格": "需求",
                    "市场分析": "立项研究", "立项调研": "立项研究", "运维": "维护", "验收": "测试验收"})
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
    manual_missing = set(MANUAL_CHECKS) if info["category"] == OPERATIONS else set()
    is_manual = bool(MANUAL.search(document))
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
        if info["category"] == REQUIREMENTS and SPEC_POINTER.fullmatch(plain):
            continue
        covered.add(document)
        covered.update(headings.values())
        # 标题须有实际正文。空节、注释、代码示例里的伪标题不能补足用户操作。
        if manual_missing and not fence and (is_manual or any(MANUAL.search(h) for h in headings.values())):
            section = " ".join(h for level, h in headings.items() if level > 1)
            manual_missing = {p for p in manual_missing if not p.search(section) and not p.search(plain)}
    if not covered:
        return set(), False

    # 立项研究可能讨论“产品需求”“部署架构”等议题，不能凭小节认领其他交付物，反之亦然。
    if info["category"] == REQUIREMENTS and research_document(info["source"], info["title"]):
        if WHITEPAPER.search(document) or TOPICS["需求"].search(document):
            raise ValueError(f'{info["source"]} 请将立项研究与白皮书、需求规格分开，再分别交付')
        return {"立项研究"}, True

    # API 示例、CLI 参考和产品操作手册的读者不同。不能用“API 使用指南”充当用户手册。
    topics = set()
    for name, pattern in TOPICS.items():
        if name == "立项研究" or (name in PRODUCT_PAGES and info["category"] != REQUIREMENTS):
            continue
        if name in {"概要设计", "详细设计", "模块设计"} and info["category"] != DESIGN:
            continue
        if name == "用户手册" and (info["category"] != OPERATIONS or manual_missing):
            continue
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
            # 白皮书的 System requirements 等环境说明不能算作一份项目需求。
            if (name == "需求" and heading in declared and heading.endswith(" requirements")
                    and heading not in {"project requirements", "product requirements"}):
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
    elif info["category"] == REQUIREMENTS:
        # 模块细节与摘要保留在分类目录，不能用同栏目的任一材料代替全项目规格。
        if re.search(r"模块需求|module requirements?|需求摘要|需求概览", document):
            topics.discard("需求")
    elif info["category"] == ACCEPTANCE:
        topics.add("测试验收")

    # 合订手册的总标题可能提及全部事项。若明确列出了专节，至少一个对应章节要有正文。
    for name in topics.copy():
        named = {header for header in declared if TOPICS[name].search(header)}
        if named and not named.intersection(covered):
            topics.remove(name)
    return topics, True


def check_product_pages(incoming, existing):
    """核对本批涉及的同版项目入口。拒绝重复规格及两个用途共用原文，保留其他版本与专题。"""
    current = [info for info, _ in incoming.values() if PRODUCT_PAGES.intersection(info.get("delivery", []))]
    if not current:
        return
    # 调用方每批只处理一个项目的一个版本。原位更新以新正文为准，其余旧入口仍在目录中。
    project, version = current[0]["project"], current[0]["version"]
    current.extend(info for key, info in existing.items()
                   if key not in incoming and not info["topic"] and info["project"] == project
                   and info["version"] == version)
    specs = [info for info in current if "需求" in info.get("delivery", [])]
    if len(specs) > 1:
        paths = "、".join(sorted(info["source"] for info in specs))
        raise ValueError(f"同版项目需求与产品需求请合并到一份完整规格，复用已归档的源路径 {paths}")
    seen = {}
    for info in current:
        for role in sorted(PRODUCT_PAGES.intersection(info.get("delivery", []))):
            other, source = seen.setdefault(info["sha256"], (role, info["source"]))
            if role != other:
                raise ValueError(f'{other}与{role}原文相同，请按读者分开编写 {source}、{info["source"]}')


def check(incoming, wanted, existing):
    """仅用本批原件补足交付项。旧清单用于核对同版入口冲突，出错时尚未写入。"""
    matches = defaultdict(list)
    versions = set()
    empty = []
    for info, body in incoming.values():
        if info["topic"]:
            continue
        versions.add(info["version"])
        topics, written = evidence(info, body)
        if {"白皮书", "需求"} <= topics and {"白皮书", "需求"}.intersection(wanted):
            raise ValueError(f'{info["source"]} 请将面向用户的白皮书与完整需求规格分开，再分别交付')
        # 首页只列入本次明确核对的事项，其他候选仍可从分类目录访问。
        info["delivery"] = sorted(topics.intersection(wanted))
        if not written:
            empty.append(info["source"])
        for key in topics:
            matches[key].append(info["source"])
    if len(versions) > 1:
        raise ValueError("不同版本不能拼成完整交付。请分批检查，同一工作区的新旧文件可明确指定 --version")
    check_product_pages(incoming, existing)
    for key in wanted:
        if matches[key]:
            print("待核实", key, "、".join(sorted(matches[key])))
    missing = [key for key in wanted if not matches[key]]
    errors = []
    if empty:
        errors.append("无独立正文 " + "、".join(sorted(empty)))
    if missing:
        errors.append("未找到交付内容 " + "、".join(missing))
        if "用户手册" in missing:
            errors.append("请在用户手册中介绍配置方法、各项作用和查看结果的方式，无可调项时明确说明")
    if errors:
        raise ValueError("。".join(errors) + "。请先在源项目补齐并核实，再按同一范围预览")
