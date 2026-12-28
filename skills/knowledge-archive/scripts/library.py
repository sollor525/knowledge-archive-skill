"""管理原件清单、可点击的 Markdown 索引以及带冲突保护的本地写入。"""

import errno
import json
import os
import re
import tempfile
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

import reading
from categories import FOLDERS, REQUIREMENTS
from sources import classify, component, digest, eligible, relative, safe_path, title_of


HOME = reading.HOME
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
        return {"format": 2, "files": {}, "indexes": {}, "preferred": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("format") not in (1, 2)
            or not isinstance(data.get("files"), dict)
            or not isinstance(data.get("indexes"), dict)):
        raise ValueError(f"清单损坏或版本不兼容 {path}")
    preferred = data.get("preferred", {})
    if not isinstance(preferred, dict):
        raise ValueError("主读版本格式错误")
    for project, version in preferred.items():
        component(project)
        component(version)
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
        if data["format"] == 2:
            path = relative(info.get("path"))
            if (path != info["path"] or not path.startswith(base + "/") or not path.endswith(".md")
                    or not re.fullmatch(r"[0-9a-f]{64}", str(info.get("saved", "")))
                    or not isinstance(info.get("edits"), list)
                    or ("override" in info and info["override"] not in tuple(FOLDERS))
                    or not isinstance(info.get("delivery", []), list)
                    or not all(isinstance(v, str) for v in info.get("delivery", []))):
                raise ValueError(f"阅读副本记录无效 {key}")
        elif set(info) - fields:
            raise ValueError(f"旧版记录中存在未知字段 {key}")
    for key, checksum in data["indexes"].items():
        if (relative(key) != key or not re.fullmatch(r"[0-9a-f]{64}", str(checksum))
                or not re.fullmatch(r"00-知识索引\.md|项目/[^/]+/(?:00-项目索引|[^/]+/00-目录)\.md|技术知识/[^/]+/00-专题索引\.md", key)):
            raise ValueError(f"索引记录无效 {key}")
    return data


def source_label(info):
    """区分 Git 快照与工作区，工作区的提交号只代表基线。"""
    stamp = info["commit"][:10]
    if info["origin"] == "Git":
        return f'Git {info["branch"]} @ {stamp}'
    if stamp:
        return f'工作区，基线 {info["branch"]} @ {stamp}'
    return "工作区"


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
            if body is None:
                # 仅处理清单登记且在预检后仍未变动的旧路径，先写好新副本再移除旧副本。
                if old is None or existing(dest) != old:
                    raise ValueError(f"旧文档在预检后发生变化 {key}")
                dest.unlink()
            else:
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

    # 只尝试移除本批迁出的空目录。Obsidian 配置、手写笔记等未登记内容保持原样。
    parents = {p for key, _, body in written if body is None
               for p in PurePosixPath(key).parents if p.parts}
    for folder in sorted(parents, key=lambda part: -len(part.parts)):
        try:
            safe_path(root, folder.as_posix()).rmdir()
        except OSError as error:
            if error.errno not in (errno.ENOENT, errno.ENOTEMPTY, errno.EEXIST):
                raise OSError(f"清单已更新，但空目录未能清理 {folder}") from error


def documents(catalog):
    """清单保留稳定来源标识，向读者展示实际的库内路径。"""
    return {info.get("path", key): info for key, info in catalog["files"].items()}


def snapshot(root, catalog, scopes=None):
    """并行读取受管文件，覆盖或迁移前核对所有原件和导航页的摘要。"""
    managed = documents(catalog)
    if len(managed) != len(catalog["files"]):
        raise ValueError("清单中有重复的阅读路径")
    check_names([*managed, *catalog["indexes"]])
    if scopes is not None:
        managed = {k: v for k, v in managed.items() if reading.scope(v) in scopes}

    def checked(path):
        """检测原件缺失、手改和链接跳转，不能把库内改动当作新来源。"""
        data = existing(safe_path(root, path))
        if data is None:
            raise ValueError(f"缺少已登记的文件 {path}")
        if path in managed:
            reading.original(managed[path], data)
        elif digest(data) != catalog["indexes"][path]:
            raise ValueError(f"索引有手工内容，请先移到独立笔记 {path}")
        return path, data

    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(pool.map(checked, [*managed, *catalog["indexes"]]))


def update_home(before, generated, prefix, new_project):
    """兼容旧版知识索引，只替换目标项目的入口，保留其他快捷链接。"""
    entry = "](" + reading.url(prefix + reading.PROJECT) + ")"
    link = next(line for line in generated.decode().splitlines() if entry in line)
    lines = before.decode().splitlines(keepends=True)
    hits = [i for i, line in enumerate(lines) if entry in line]
    if len(hits) == 1:
        lines[hits[0]] = link + "\n"
    elif not hits and new_project:
        if "## 项目\n" in lines:
            lines.insert(lines.index("## 项目\n") + 2, link + "\n")
        else:
            lines.extend(["\n## 项目\n\n", link + "\n"])
    else:
        raise ValueError("无法唯一定位知识索引中的项目入口")
    return "".join(lines).encode()


def plain_links(info, body):
    """找出阅读副本中只能显示为文本的原文链接。"""
    text = body.decode()
    return {raw for start, length, raw in info["edits"]
            if raw and not reading.INLINE.fullmatch(text[start:start + length])}


def prepare(root, catalog, incoming, *, organize=False, project=None, prefer=None, checked_topics=(),
            latest=None):
    """生成本批更新计划。按已核对的事项更新入口，旧目录和过滤项只经显式整理处理。"""
    if catalog["format"] == 1 and not organize:
        raise ValueError("旧版知识库请先运行 organize 预览，再用 organize --apply 整理")
    scopes = None if organize else {reading.scope(v) for v, _ in incoming.values()}
    # 单项目更新只读写该项目和公共入口，其他项目可继续使用各自的目录格式。
    scoped, other_indexes = catalog, {}
    if latest is not None:
        if not scopes or len(scopes) != 1 or not next(iter(scopes)).startswith("项目/"):
            raise ValueError("请为 --latest 选择一个项目的正式文档")
        prefix = next(iter(scopes)) + "/"
        other_indexes = {k: v for k, v in catalog["indexes"].items()
                         if k != HOME and not k.startswith(prefix)}
        scoped = dict(catalog, files={k: v for k, v in catalog["files"].items() if k.startswith(prefix)},
                      indexes={k: v for k, v in catalog["indexes"].items() if k not in other_indexes})
    if not organize and needs_migration(scoped):
        if latest is not None:
            raise ValueError("当前项目仍使用旧分类，请先核对本项目目录")
        raise ValueError("旧项目分类请先预览 organize，核对后再用 organize --apply 整理")
    before = snapshot(root, scoped, scopes)
    untouched = {}
    files = {}
    bodies = {}
    counts = Counter()
    preferred = catalog.get("preferred", {}).copy()
    for key, old in catalog["files"].items():
        if scopes is not None and reading.scope(old) not in scopes:
            untouched[key] = old
            continue
        if organize and not old["topic"] and not eligible(old["source"], old["title"]):
            counts["移出"] += 1
            continue
        body = reading.original(old, before[old.get("path", key)])
        info = old.copy()
        if organize and not old["topic"]:
            # 旧分类曾以 modules/ 为准，必须从还原的原文重新判断，不能沿用错误标签。
            title = title_of(old["source"], body)
            kind = classify(old["source"], title, body, old.get("override"),
                            include_research=old["category"] == REQUIREMENTS)
            if not kind:
                counts["移出"] += 1
                continue
            info.update(category=kind, title=title)
        files[key] = info
        bodies[key] = body

    if prefer:
        if not any(v["project"] == project and not v["topic"] and v["version"] == prefer
                   for v in files.values()):
            raise ValueError(f"项目 {project} 没有可用的版本 {prefer}")
        preferred[project] = component(prefer)

    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for key, (info, body) in sorted(incoming.items()):
        if not eligible(info["source"], info["title"]):
            raise ValueError(f'不符合 Markdown 归档范围 {info["source"]}')
        previous = latest.get(key, key) if latest is not None else key
        prior = files.get(previous)
        if previous != key:
            if prior is None or key in files or prior["project"] != info["project"] or prior["topic"]:
                raise ValueError(f"来源冲突 {previous} → {key}")
            del files[previous], bodies[previous]
        if prior and latest is not None:
            roles = set(prior.get("delivery", [])).difference(checked_topics)
            if roles and "立项研究" not in info.get("delivery", []):
                info = dict(info, delivery=sorted(roles.union(info.get("delivery", []))))
        if prior and previous == key and any(prior[k] != info[k] for k in ("source", "project", "topic")):
            raise ValueError(f"其他来源已占用该位置 {key}")
        if prior and previous == key and all(prior.get(k) == info.get(k) for k in ("sha256", "category", "version", "override")):
            # 同一正文只替换本次复核的用途。纠正旧版误列的项目需求入口，同时保留未复核的用途。
            if "delivery" in info:
                retained = set(prior.get("delivery", [])).difference(checked_topics)
                if "立项研究" in info["delivery"]:
                    # 独立研究的章节可能曾被旧版误列为规格或设计，复核后去掉这些错误入口。
                    retained.clear()
                roles = sorted(retained.union(info["delivery"]))
                if roles != prior.get("delivery", []):
                    files[key]["delivery"] = roles
                    counts["更新"] += 1
                    continue
            counts["不变"] += 1
            continue
        files[key] = dict(info, updated=stamp)
        bodies[key] = body
        counts["更新" if prior else "新增"] += 1

    reading.arrange(files, preferred)
    all_files = {**untouched, **files}
    pages = reading.indexes(all_files)
    if latest is not None:
        pages = {k: v for k, v in pages.items() if k.startswith(prefix) or k == HOME}
        if HOME in before and before[HOME] != pages[HOME]:
            old_home = reading.indexes(catalog["files"])[HOME]
            if pages[HOME] == old_home:
                pages[HOME] = before[HOME]
            elif old_home != before[HOME]:
                pages[HOME] = update_home(before[HOME], pages[HOME], prefix, not scoped["files"])
    check_names([*(v["path"] for v in all_files.values()), *pages, *other_indexes])
    targets = reading.references(files, bodies)
    desired = {}
    for key, info in files.items():
        # 只检查本次选入的交付文档。历史版本和未选中的资料不参与本批缺项判断。
        checked = bool(checked_topics) and key in incoming and not info["topic"]
        rendered = reading.render(info, bodies[key], targets, checked)
        if reading.original(info, rendered) != bodies[key]:
            raise ValueError(f"阅读副本未能还原原文 {key}")
        # 即使引用方和改名目标一并选入，也要检查仍指向旧路径的链接。
        old = scoped["files"].get(latest.get(key, key)) if latest is not None else None
        if old and before[old["path"]] != rendered:
            prior_body = before[old["path"]]
            lost = plain_links(info, rendered) - plain_links(old, prior_body)
            if lost:
                original = reading.original(old, prior_body).decode()
                for link in sorted(lost):
                    if link in original:
                        raise ValueError(f'更新会使 {info["source"]} 的原有链接失效，请修订并一同同步 {link}')
        desired[info["path"]] = rendered
    desired.update(pages)
    check_names(set(before) | set(desired))

    def check_new(key):
        """未登记的同名文件属于用户，预检发现冲突即停止整批写入。"""
        dest = safe_path(root, key)
        if dest.exists():
            raise ValueError(f"目标已有未登记的内容 {key}")

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(check_new, sorted(set(desired) - set(before))))
    changes = {key: (before.get(key), body) for key, body in desired.items()
               if before.get(key) != body}
    for key in sorted(set(before) - set(desired)):
        changes[key] = (before[key], None)
    updated = {"format": 2, "files": all_files, "preferred": preferred,
               "indexes": {**other_indexes, **{key: digest(body) for key, body in pages.items()}}}
    return updated, changes, counts


def needs_migration(catalog):
    """旧目录仍可按摘要校验和只读检索，显式整理后才能按新规则增量归档。"""
    return any(not v["topic"] and (v["category"] not in FOLDERS or
               v.get("path", "").split("/")[2:3] != [FOLDERS[v["category"]]])
               for v in catalog["files"].values())


def verify(root, catalog):
    """验证原始摘要、阅读副本与导航的一致性。旧库可先校验再整理。"""
    snapshot(root, catalog)
    if catalog["format"] == 1 or needs_migration(catalog):
        return []
    pages = reading.indexes(catalog["files"])
    if {k: digest(v) for k, v in pages.items()} != catalog["indexes"]:
        return ["索引与文档清单不一致"]
    return []
