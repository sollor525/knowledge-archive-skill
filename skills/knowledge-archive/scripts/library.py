"""管理原件清单、可点击的 Markdown 索引以及带冲突保护的本地写入。"""

import json
import os
import re
import tempfile
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from sources import component, digest, relative, safe_path


HOME = "00-知识索引.md"
META = ".knowledge-archive"
CATALOG = "catalog.json"


def metadata(root):
    """确保内部清单目录与锁均留在库内，拒绝重定向。"""
    folder = root / META
    for path in (folder, folder / CATALOG, folder / "write.lock"):
        if path.is_symlink() or path.resolve() != path:
            raise ValueError(f"知识库元数据路径无效 {path}")
    return folder


def load(root):
    """读取并检查清单。首次使用时允许空库，损坏或不兼容的清单不能覆盖。"""
    path = metadata(root) / CATALOG
    if not path.exists():
        return {"format": 1, "files": {}, "indexes": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("format") != 1
            or not isinstance(data.get("files"), dict)
            or not isinstance(data.get("indexes"), dict)):
        raise ValueError(f"清单损坏或版本不兼容 {path}")
    fields = {"title", "category", "source", "project", "topic", "version",
              "origin", "branch", "commit", "sha256", "updated", "workspace"}
    for key, info in data["files"].items():
        if (not isinstance(info, dict) or not all(isinstance(info.get(k), str) for k in fields)
                or not re.fullmatch(r"[0-9a-f]{64}", info["sha256"])):
            raise ValueError(f"清单记录不完整 {key}")
        topic = info["topic"]
        component(info["project"])
        base = "技术知识/" + component(topic) if topic else "项目/" + component(info["project"])
        source = relative(info["source"])
        valid = {base + "/" + component(info["version"]) + "/" + source}
        if topic:
            valid.add(base + "/" + source)
        if key not in valid or key != relative(key):
            raise ValueError(f"清单路径与来源不一致 {key}")
    for key, checksum in data["indexes"].items():
        if (relative(key) != key or not re.fullmatch(r"[0-9a-f]{64}", str(checksum))
                or not re.fullmatch(r"00-知识索引\.md|项目/[^/]+/00-项目索引\.md|技术知识/[^/]+/00-专题索引\.md", key)):
            raise ValueError(f"索引记录无效 {key}")
    return data


def escape(text):
    """避免标题中的括号、链接、换行或 HTML 改变生成索引的结构。"""
    plain = " ".join(text.split()).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\\[\]*_~\x60|])", r"\\\1", plain)


def link(label, target):
    """生成跨平台相对链接，保留可读的中文目录并转义 Markdown 特殊字符。"""
    return "[" + escape(label) + "](" + re.sub(
        r"[\s()\[\]#%?<>]", lambda match: quote(match.group(0)), target
    ) + ")"


def source_label(info):
    """区分 Git 快照与工作区，工作区的提交号只代表基线。"""
    stamp = info["commit"][:10]
    if info["origin"] == "Git":
        return f'Git {info["branch"]} @ {stamp}'
    if stamp:
        return f'工作区，基线 {info["branch"]} @ {stamp}'
    return "工作区"


def indexes(files):
    """按项目或共享专题建导航。索引只链接原件，不改原文件和文中的相对路径。"""
    if not files:
        return {}
    grouped = defaultdict(list)
    for key, info in sorted(files.items()):
        scope, name, rest = key.split("/", 2)
        grouped[(scope, name)].append((rest, info))

    output = {}
    home = ["---", "tags: [knowledge/index]", "---", "", "# 知识索引", "",
            f"已归档 {len(files)} 份文档和附件。按项目查版本，按专题查可复用的技术经验。", ""]
    relations = defaultdict(set)
    for info in files.values():
        if info["topic"] and ("项目", info["project"]) in grouped:
            relations["项目", info["project"]].add(("技术知识", info["topic"], "00-专题索引.md"))
            relations["技术知识", info["topic"]].add(("项目", info["project"], "00-项目索引.md"))
    for scope in ("项目", "技术知识"):
        sections = [(name, rows) for (kind, name), rows in grouped.items() if kind == scope]
        if not sections:
            continue
        home.extend(["## " + scope, ""])
        for name, rows in sections:
            page = "00-项目索引.md" if scope == "项目" else "00-专题索引.md"
            index_path = f"{scope}/{name}/{page}"
            home.append(f"- {link(name, index_path)} · {len(rows)} 份")
            tag = "project" if scope == "项目" else "topic"
            lines = ["---", f"tags: [knowledge/{tag}]", "---", "", "# " + escape(name), "",
                     link("返回知识索引", "../../" + HOME), "",
                     "原件按来源目录保留。工作区的提交号仅标明当时的代码基线。", ""]
            related = sorted(relations[scope, name])
            if related:
                lines.extend(["关联资料 · " + " · ".join(
                    link(other, f"../../{kind}/{other}/{index}") for kind, other, index in related
                ), ""])
            groups = defaultdict(list)
            for rest, info in rows:
                groups[info["category"]].append((rest, info))
            lines.extend([" · ".join(link(g, "#" + g).replace("(%23", "(#", 1)
                                      for g in sorted(groups)), ""])
            for group in sorted(groups):
                lines.extend(["## " + escape(group), ""])
                for rest, info in sorted(groups[group], key=lambda row: (row[1]["version"], row[0])):
                    details = f'{info["version"]} · {source_label(info)} · {info["updated"][:10]}'
                    lines.append(f'- {link(info["title"], rest)} · {escape(details)}')
                lines.append("")
            output[index_path] = "\n".join(lines).encode()
        home.append("")
    output[HOME] = "\n".join(home).encode()
    return output


def check_names(keys):
    """校验文件和目录的大小写、Unicode 规范化碰撞，便于 Windows 同步。"""
    names = {}
    files = set()
    for key in sorted(keys):
        parts = key.split("/")
        for i in range(1, len(parts) + 1):
            part = "/".join(parts[:i])
            folded = unicodedata.normalize("NFC", part).casefold()
            old = names.setdefault(folded, part)
            if old != part or old in files:
                raise ValueError(f"文件名或目录冲突 {old} 与 {key}")
        files.add(key)


def existing(path):
    """区分原件未建立、文件内容为空和非法目录占位。"""
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError(f"预期为文件 {path}")
    return path.read_bytes()


def prepare(root, catalog, incoming):
    """先核对全部目标，再生成写入计划。人工编辑、同名抢占和跨项目覆盖均拒绝。"""
    files = catalog["files"].copy()
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    counts = Counter()
    changes = {}
    for key, (info, body) in sorted(incoming.items()):
        prior = files.get(key)
        if prior and any(prior[k] != info[k] for k in ("source", "project", "topic")):
            raise ValueError(f"其他来源已占用该位置 {key}")
        path = safe_path(root, key)
        old = existing(path)
        if old is not None and (not prior or digest(old) != prior["sha256"]):
            raise ValueError(f"目标已有手工内容或修改，请先保留批注并核对 {key}")
        if (prior and old == body and prior["category"] == info["category"]
                and prior["version"] == info["version"]):
            counts["不变"] += 1
            continue
        files[key] = dict(info, updated=stamp)
        if old != body:
            changes[key] = (old, body)
        counts["更新" if prior else "新增"] += 1

    pages = indexes(files)
    check_names([*files, *pages])
    page_hashes = {}
    for key, body in pages.items():
        old = existing(safe_path(root, key))
        if old is not None and digest(old) != catalog["indexes"].get(key):
            raise ValueError(f"索引有手工内容，请先移到独立笔记 {key}")
        if old != body:
            changes[key] = (old, body)
        page_hashes[key] = digest(body)
    updated = {"format": 1, "files": files, "indexes": page_hashes}
    return updated, changes, counts


@contextmanager
def locked(root):
    """用目录互斥同一库的本机写入。进程异常留下锁时提示用户核实。"""
    folder = metadata(root)
    folder.mkdir(parents=True, exist_ok=True)
    lock = folder / "write.lock"
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise ValueError(f"库正在写入，请检查写入任务和锁目录 {lock}") from error
    try:
        yield
    finally:
        lock.rmdir()


def replace(path, before, body):
    """在目标目录内完成单文件原子替换，发布前再次确认原版本。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".kb-", delete=False) as f:
            temp = Path(f.name)
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
        if path.is_symlink() or existing(path) != before:
            raise ValueError(f"写入前目标已变化 {path}")
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def commit(root, old_catalog, updated, changes):
    """最后发布清单。普通 I/O 失败时只回退本批已写入且无人再改的文件。"""
    path = metadata(root) / CATALOG
    before = existing(path)
    if before is not None and json.loads(before) != old_catalog:
        raise ValueError("清单在预检后发生改变，请重试")
    if before is None and old_catalog["files"]:
        raise ValueError("清单在预检后丢失，请核对知识库")
    written = []
    try:
        for key, (old, body) in changes.items():
            dest = safe_path(root, key)
            replace(dest, old, body)
            written.append((key, old, body))
        if updated != old_catalog:
            payload = json.dumps(updated, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
            replace(path, before, payload.encode())
    except (OSError, ValueError) as error:
        failures = []
        for key, old, body in reversed(written):
            try:
                dest = safe_path(root, key)
                if existing(dest) != body:
                    raise ValueError(f"回退前文件已变化 {key}")
                if old is None:
                    dest.unlink()
                else:
                    replace(dest, body, old)
            except (OSError, ValueError) as problem:
                failures.append(str(problem))
        if failures:
            raise ValueError(f"{error}，下列回退失败 {failures}") from error
        raise


def verify(root, catalog):
    """检查清单、原件摘要和索引内容，返回全部异常路径。"""
    files = catalog["files"]
    pages = indexes(files)
    check_names([*files, *pages])
    wrong = []
    if {k: digest(v) for k, v in pages.items()} != catalog["indexes"]:
        wrong.append("索引清单与文档清单不一致")
    expected = {k: info["sha256"] for k, info in files.items()}
    expected.update(catalog["indexes"])

    def mismatched(key):
        """逐一比对磁盘内容，只保留不一致的路径，缺失文件也属于校验异常。"""
        data = existing(safe_path(root, key))
        return data is None or digest(data) != expected[key]

    with ThreadPoolExecutor(max_workers=8) as pool:
        wrong.extend(key for key, bad in zip(expected, pool.map(mismatched, expected)) if bad)
    return wrong
