#!/usr/bin/env python3
"""个人知识库的命令行入口。使用标准库，只读检索与显式写入分离。"""

import argparse
import json
import os
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path

import delivery
import library
import reading
from sources import DOCUMENTS, collect, component, digest, git, local_path, project_root, relative, revision, safe_path


def settings(args, repo):
    """读取用户目录中的可信配置，项目仓库内的文件不能指定归档目的地。"""
    config = Path(os.environ.get(
        "KNOWLEDGE_ARCHIVE_CONFIG", str(Path.home() / ".config/knowledge-archive/config.json")
    )).expanduser()
    if not config.is_absolute():
        raise ValueError("配置文件应使用绝对路径")
    cfg = {}
    if config.exists() or "KNOWLEDGE_ARCHIVE_CONFIG" in os.environ:
        cfg = json.loads(config.read_text(encoding="utf-8-sig"))
    if not isinstance(cfg, dict) or not isinstance(cfg.get("projects", {}), dict):
        raise ValueError(f"无效的个人配置 {config}")
    override = args.root or os.environ.get("KNOWLEDGE_ARCHIVE_ROOT")
    location = override or cfg.get("root")
    if not location:
        raise ValueError(f"尚未指定知识库，请配置 {config} 或提供 --root")
    dest = local_path(location)
    if not dest.is_absolute():
        raise ValueError("知识库根目录需要绝对路径")
    root = dest.resolve()
    if root == Path(root.anchor) or (root.exists() and not root.is_dir()):
        raise ValueError("请使用专门的知识库目录")
    bound = {}
    for directory, entry in cfg.get("projects", {}).items():
        local = local_path(directory)
        if (not local.is_absolute() or not isinstance(entry, dict)
                or not isinstance(entry.get("auto_archive", False), bool)):
            raise ValueError(f"无效的项目配置 {directory}")
        if local.resolve() == repo:
            bound = entry
    project = component(args.project or bound.get("name") or repo.name or "个人")
    enabled = bool(bound.get("auto_archive") and not override
                   and project == (bound.get("name") or repo.name))
    return root, project, enabled, bool(bound.get("name") or args.project)


def parser():
    """统一命令行参数。预览为默认动作，检索默认限当前项目和共享专题。"""
    cli = argparse.ArgumentParser(description="归档项目文档和通用技术笔记，按出处检索原文")
    cli.add_argument("--root", help="指定个人知识库的绝对路径")
    cli.add_argument("--repo", help="指定项目根目录，默认为 Git 根目录或当前目录")
    cli.add_argument("--project", help="显式选择项目名称")
    subs = cli.add_subparsers(dest="action", required=True)
    subs.add_parser("status", help="查看当前项目、库位置和自动归档偏好")
    save = subs.add_parser("archive", help="预览或执行归档")
    save.add_argument("paths", nargs="+", help="相对项目根的目录或 Markdown 正式文档")
    save.add_argument("--ref", help="从本地 Git 分支、标签或提交读取")
    save.add_argument("--version", help="用于检索和区分文档的版本名")
    save.add_argument("--latest", action="store_true",
                      help="按项目源路径更新唯一正文，未指定版本时沿用原条目的版本")
    save.add_argument("--rename", nargs=2, action="append", default=[], metavar=("旧源路径", "新源路径"),
                      help="配合 --latest 明确指定已核实的源文件改名，可重复")
    save.add_argument("--topic", help="将可跨项目复用的资料归入指定公共专题")
    save.add_argument("--category", help="指定项目类别（需求文档、开发设计、测试验收、接口与集成、部署与运维）")
    save.add_argument("--require", metavar="事项列表",
                      help="检查本次交付，缺项时不写入。用逗号选择 " + "、".join(delivery.TOPICS))
    save.add_argument("--apply", action="store_true", help="执行已获授权的本地写入")
    tidy = subs.add_parser("organize", help="预览全库项目五类目录，移出一次性报告和过程记录")
    tidy.add_argument("--prefer-version", help="同源文档以指定项目的这个版本为主，其他版本另列")
    tidy.add_argument("--apply", action="store_true", help="整理全库并移出被排除的受管副本")
    search = subs.add_parser("search", help="按标题、路径、类型和正文查找，多个关键词需全部匹配")
    search.add_argument("terms", nargs="*", help="不填时按范围列出原件")
    search.add_argument("--all", action="store_true", help="扩展到所有项目")
    search.add_argument("--project-only", action="store_true", help="排除公共技术专题")
    search.add_argument("--topic", help="只查指定公共专题")
    search.add_argument("--category", help="只查指定分类")
    search.add_argument("--version", help="只查指定版本")
    search.add_argument("--limit", type=int, default=10, help="最多显示多少条结果")
    read = subs.add_parser("read", help="按检索结果的库内路径读取原文")
    read.add_argument("path", help="清单中登记的相对路径")
    read.add_argument("--start", type=int, default=1, help="起始行，从 1 开始")
    read.add_argument("--lines", type=int, default=60, help="最多读取多少行")
    subs.add_parser("verify", help="校验所有原件摘要和索引")
    return cli


def check_project(files, project, repo, named):
    """同名项目来自不同目录时要求显式选择别名，不把绝对路径写入共享清单。"""
    if named:
        return
    identity = digest(os.fsencode(os.path.normcase(str(repo))))
    if any(not f["topic"] and f["project"].casefold() == project.casefold()
           and f["workspace"] != identity for f in files.values()):
        raise ValueError("发现其他目录的同名项目，请用 --project 确认项目名或指定不同别名")


def align_versions(files, incoming, version, category):
    """同一目录的同一分支再次归档时沿用已有版本，避免首次提交后重复建档。"""
    # 来源包括项目、专题及分支，防止不同交付版本相互覆盖。
    fields = ("workspace", "project", "topic", "source", "origin", "branch")
    previous = {}
    shared = {}
    identity = ("workspace", "project", "source", "branch", "origin", "sha256")
    for key, info in files.items():
        previous.setdefault(tuple(info[k] for k in fields), []).append(key)
        if info["topic"]:
            shared[tuple(info[k] for k in identity)] = key
    aligned = {}
    for key, (info, body) in incoming.items():
        known = previous.get(tuple(info[k] for k in fields), [])
        # 整目录导入时复用相同来源的相同专题版本，不自动把项目内的新内容发布到共享区。
        same = shared.get(tuple(info[k] for k in identity))
        if not known and not info["topic"] and not version and not category and same:
            aligned[same] = (files[same], body)
            continue
        if not version and key not in known and known:
            if len(known) != 1:
                raise ValueError(f'原件有多个已归档版本，请用 --version 指定 {info["source"]}')
            key = known[0]
            info = dict(info, version=files[key]["version"])
        if info["topic"] and not category and key in known:
            info = dict(info, category=files[key]["category"])
        if key in aligned:
            raise ValueError(f"多份原件映射到同一位置 {key}")
        aligned[key] = (info, body)
    return aligned


def align_latest(files, incoming, project, version, renames, repo):
    """只按唯一来源或明确的改名映射更新。标题或摘要相同仅提示核对。"""
    known = {}
    for key, info in files.items():
        if info["project"] == project and not info["topic"]:
            known.setdefault(info["source"], []).append(key)
    selected = {item["source"] for item, _ in incoming.values()}
    moves = {}
    for old, new in renames:
        old, new = relative(old), relative(new)
        if new not in selected or old in selected or new in moves or old in moves.values():
            raise ValueError(f"改名映射冲突或新文件未选入 {old} → {new}")
        if (old in known) == (new in known):
            raise ValueError(f"改名前后应只有一个已归档来源 {old} → {new}")
        if old in known:  # 已成功改名的重复预览仍能按新来源核对
            moves[new] = old

    def numeric(label):
        if re.fullmatch(r"[vV]?\d+(?:\.\d+){0,3}", label):
            parts = tuple(map(int, label.lstrip("vV").split(".")))
            return parts + (0,) * (4 - len(parts))

    result, previous = {}, {}
    for info, body in incoming.values():
        source = info["source"]
        keys = known.get(moves.get(source, source), [])
        if len(keys) > 1:
            raise ValueError(f"同一来源已存在多个版本，请先核对 {source}：{keys}")
        old = files[keys[0]] if keys else None
        if not old:
            for added, _ in result.values():
                if info["sha256"] == added["sha256"]:
                    raise ValueError(f"本批有相同正文 {added['source']} 与 {source}")
            for candidates in known.values():
                for candidate in candidates:
                    other = files[candidate]
                    if other["title"] == info["title"] or other["sha256"] == info["sha256"]:
                        raise ValueError(f"请核对是否改名 {other['source']} → {source}，确认后用 --rename 指定")
        edition = version or (old["version"] if old else "工作区")
        key = relative(f"项目/{project}/{edition}/{source}")
        if old:
            a, b = numeric(old["version"]), numeric(edition)
            if a and b and b < a:
                raise ValueError(f"库内版本较新，先核实并合并 {source}：{old['version']} → {edition}")
            # 旧工作树可能与库内正文采用同一版本号，不能只比较标签。
            head, saved = info["commit"], old["commit"]
            if (not version and info["sha256"] != old["sha256"] and head != saved
                    and all(re.fullmatch(r"[a-f0-9]{40,64}", ref) for ref in (head, saved))
                    and git(repo, "merge-base", head, saved, optional=True).strip() == head.encode()):
                raise ValueError(f"库内提交较新，先合并 {source} 并核实适用版本，再指定 --version")
            previous[key] = keys[0]
            if key != keys[0]:
                print("更新来源", keys[0], "→", key)
        result[key] = (dict(info, version=edition), body)
    return result, previous


def archive(args, repo, root, project, named):
    """收集获选文件并预检。本地执行时用互斥锁覆盖清单读取至数据提交的全过程。"""
    if root == repo or root in repo.parents or repo in root.parents:
        raise ValueError("请把知识库放在源项目目录以外，避免把备份再次归档")
    if args.latest and (args.ref or args.topic):
        raise ValueError("--latest 只同步项目本地正文，不能与 --ref 或 --topic 合用")
    if args.rename and not args.latest:
        raise ValueError("--rename 需要同时选择 --latest")
    if args.topic and args.require is not None:
        raise ValueError("--require 仅用于项目交付，不能与 --topic 一起使用")
    wanted = delivery.required(args.require) if args.require is not None else []
    skipped = set()
    # 先验证输入，避免无效或敏感的资料创建空库。获取锁后再次核对所依据的清单。
    baseline = library.load(root)
    overrides = {}
    if args.latest:
        for item in baseline["files"].values():
            if item["project"] == project and not item["topic"] and item.get("override"):
                overrides[item["source"]] = item["override"]
        for old_name, new_name in args.rename:
            if relative(old_name) in overrides:
                overrides[relative(new_name)] = overrides[relative(old_name)]
    incoming = collect(repo, project, args.paths, args.ref, args.version, args.topic, args.category,
                       skipped, baseline["files"], allow_empty=bool(wanted),
                       include_research="立项研究" in wanted, overrides=overrides)
    if not args.topic:
        check_project(baseline["files"], project, repo, named)
    previous = None
    if args.latest:
        incoming, previous = align_latest(baseline["files"], incoming, project, args.version, args.rename, repo)
    else:
        incoming = align_versions(baseline["files"], incoming, args.version, args.category)
    for name in sorted(skipped):
        print("跳过", name)
    if args.latest and any(relative(name) in skipped for name in args.paths):
        raise ValueError("指定的文档未能归类或不符合正式资料范围，请核对上述路径")
    if wanted:
        # 把缺项留在源项目处理。检查失败时尚未创建库、写入清单或发布任何部分。
        existing = baseline["files"]
        if previous:
            replaced = set(previous.values())
            existing = {k: v for k, v in existing.items() if k not in replaced}
        delivery.check(incoming, wanted, existing)
    with library.locked(root) if args.apply else nullcontext():
        old = library.load(root)
        if old != baseline:
            raise ValueError("归档准备期间清单已更新，请重新预览")
        new, changes, counts = library.prepare(root, old, incoming, checked_topics=wanted,
                                               latest=previous)
        if args.latest:
            selected = {new["files"][k]["path"] for k in incoming}
            for path, (_, after) in sorted(changes.items()):
                if after is None:
                    print("移出原路径", path)
                elif path in new["indexes"]:
                    print("更新索引", path)
                elif path not in selected:
                    print("更新关联文档", path)
        if args.apply:
            library.commit(root, old, new, changes)
    print("已执行" if args.apply else "仅预览", root)
    for key in sorted(incoming):
        path = new["files"][key]["path"]
        print(("写入 " if path in changes else "保留 ") + path)
    print(f"新增 {counts['新增']}，更新 {counts['更新']}，不变 {counts['不变']}，共 {len(incoming)} 份")


def organize(args, root, project):
    """只整理本库已登记的副本，预览列出将移出阅读目录的全部文件。"""
    with library.locked(root) if args.apply else nullcontext():
        old = library.load(root)
        if not old["files"]:
            raise ValueError("知识库为空，没有需要整理的文件")
        new, changes, counts = library.prepare(
            root, old, {}, organize=True, project=project, prefer=args.prefer_version
        )
        if args.apply:
            library.commit(root, old, new, changes)
    print("已整理" if args.apply else "仅预览", root)
    for key in sorted(set(old["files"]) - set(new["files"])):
        print("移出", old["files"][key].get("path", key))
    for key, item in sorted(new["files"].items()):
        source = old["files"][key].get("path", key)
        if item["path"] != source:
            print("调整", source, "→", item["path"])
    moved = sum(old["files"][k].get("path", k) != v["path"] for k, v in new["files"].items())
    print(f'保留 {len(new["files"])} 篇，移出 {counts["移出"]} 份，调整路径 {moved} 篇，'
          f'索引 {len(new["indexes"])} 份，文件变更 {len(changes)} 项')


def matches(args, project, info):
    """先按权限范围和版本过滤，再读取对应正文，防止无关项目混入开发上下文。"""
    if args.topic:
        if info["topic"] != args.topic:
            return False
    elif info["topic"]:
        if args.project_only:
            return False
    elif not args.all and info["project"] != project:
        return False
    if (args.version and args.version.replace("/", "／") != info["version"]
            and not (info["origin"] == "Git" and args.version == info["branch"])):
        return False
    return not args.category or args.category.casefold() in info["category"].casefold()


def rank(key, info, terms, root, branch):
    """按标题、原文件名、类别和全文评分，返回命中片段与行号。"""
    title = info["title"].casefold()
    path = info["source"].casefold()
    meta = (title + " " + path + " " + info["category"] + " " + info["branch"]).casefold()
    score = 3 if info["version"] == branch.replace("/", "／") else 0
    snippet = ""
    if terms:
        # 同名模块优先于标题包含该名称的衍生模块，兼容下划线、空格与连字符。
        phrase = " ".join(terms)
        stem = Path(path).stem.replace("_", " ").replace("-", " ")
        if title.split(" · ")[0] == phrase or stem == phrase:
            score += 35
        elif title.startswith(phrase):
            score += 12
        text = ""
        if Path(key).suffix.lower() in DOCUMENTS:
            body = safe_path(root, key).read_bytes()
            if digest(body) == info.get("saved", info["sha256"]):
                body = reading.original(info, body)
            text = body.decode("utf-8-sig")
        folded = text.casefold()
        for term in terms:
            if term in title:
                score += 20
            elif term in Path(path).name:
                score += 13
            elif term in meta:
                score += 8
            elif term in folded:
                score += 3
            else:
                return None
        best = 0
        for number, line in enumerate(text.splitlines(), 1):
            lowered = line.casefold()
            hits = sum(t in lowered for t in terms)
            if hits > best:
                first = min(lowered.find(t) for t in terms if t in lowered)
                start = max(0, first - 48)
                snippet = f"  L{number}  " + line[start:start + 170].strip()
                best = hits
                if hits == len(terms):
                    break
    return score, snippet


def search(args, root, project, branch, files):
    """列出可直接用于 read 的路径、版本、来源以及最相关的原文行。"""
    if args.limit <= 0 or (args.project_only and (args.topic or args.all)):
        raise ValueError("需要正数条数，--project-only 与 --topic、--all 互斥")
    terms = [t.casefold() for t in args.terms if t.strip()]
    keys = [k for k, info in files.items() if matches(args, project, info)]

    def lookup(key):
        """每份原件独立读取，只将评分与片段返回主线程，读取失败直接报告。"""
        return rank(key, files[key], terms, root, branch)

    # 跨盘读取延迟高。先限制项目范围，再做有限并发，最后按分数和路径稳定排序。
    with ThreadPoolExecutor(max_workers=8) as pool:
        hits = pool.map(lookup, keys) if terms else map(lookup, keys)
        results = [(-hit[0], key, hit[1]) for key, hit in zip(keys, hits) if hit is not None]
    print(f"匹配 {len(results)} 份，显示 {min(args.limit, len(results))} 份")
    for _, key, snippet in sorted(results)[:args.limit]:
        info = files[key]
        print(key)
        title = info["title"]
        label = title if title.endswith(" · " + info["category"]) else title + " · " + info["category"]
        print(f'  {label} · {info["version"]} · {library.source_label(info)}')
        if snippet:
            print(snippet)


def read(args, root, files):
    """只读取已登记的原件，给出原始行号并标明库内手工修改。"""
    if args.path not in files:
        raise ValueError("请提供 search 返回的完整库内路径")
    if args.start < 1 or args.lines < 1:
        raise ValueError("起始行和行数应为正整数")
    info = files[args.path]
    path = safe_path(root, args.path)
    body = path.read_bytes()
    print(f'{info["project"]} · {info["version"]} · {library.source_label(info)}')
    print(f'原路径 {info["source"]} · 归档于 {info["updated"]}')
    if digest(body) != info.get("saved", info["sha256"]):
        print("注意，库内原件与归档摘要不一致，请核对改动。")
    else:
        body = reading.original(info, body)
    if path.suffix.lower() not in DOCUMENTS:
        raise ValueError("仅可读取 Markdown 文档")
    lines = body.decode("utf-8-sig").splitlines()
    if args.start > len(lines) + 1:
        raise ValueError(f"起始行超出全文 {len(lines)} 行")
    for number, line in enumerate(lines[args.start - 1:args.start - 1 + args.lines], args.start):
        print(f"{number:>5}  {line}")


def main():
    """分发命令。预检、文件、Git 和校验失败均通过非零退出码反馈。"""
    args = parser().parse_args()
    repo = project_root(args.repo)
    root, project, enabled, named = settings(args, repo)
    if args.action == "archive":
        archive(args, repo, root, project, named)
        return
    if args.action == "organize":
        organize(args, root, project)
        return
    catalog = library.load(root)
    files = library.documents(catalog)
    if args.action == "status" or (args.action == "search" and not args.all and not args.topic):
        check_project(files, project, repo, named)
    if args.action == "status":
        branch, commit = revision(repo)
        print("知识库", root)
        print("项目", project, repo)
        print("代码基线", branch, commit[:10])
        print("本项目任务内自动归档", "已启用" if enabled else "未启用")
        print("项目资料", sum(not v["topic"] and v["project"] == project for v in files.values()))
        print("共享资料", sum(bool(v["topic"]) for v in files.values()))
    elif args.action == "search":
        search(args, root, project, revision(repo)[0], files)
    elif args.action == "read":
        read(args, root, files)
    elif args.action == "verify":
        if not files and not (library.metadata(root) / library.CATALOG).is_file():
            raise ValueError("知识库为空或缺少清单")
        wrong = library.verify(root, catalog)
        if wrong:
            raise ValueError("校验失败\n" + "\n".join(wrong))
        if library.needs_migration(catalog):
            print("当前是旧目录，已核对原件和索引摘要。使用 organize 预览分类迁移。")
        print(f'校验通过，原件 {len(files)} 份，索引 {len(catalog["indexes"])} 份')
        print(" ".join(f"{k} {v}" for k, v in sorted(Counter(x["category"] for x in files.values()).items())))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as exc:
        print("错误", exc, file=sys.stderr)
        sys.exit(1)
