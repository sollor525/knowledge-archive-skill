"""读取项目资料并准备归档路径。只从调用方选定的文件或本地 Git 对象读取。"""

import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path, PurePosixPath


# 目录只收文档和常见配图。交付样例及源码须以文件名逐一指定。
DOCUMENTS = {".md", ".markdown", ".rst", ".txt", ".adoc", ".pdf", ".docx",
             ".pptx", ".xlsx", ".png", ".jpg", ".jpeg", ".gif", ".webp"}
ATTACHMENTS = {".c", ".h", ".py", ".rs", ".go", ".js", ".ts", ".java", ".sh",
               ".cpp", ".hpp", ".csv", ".json", ".html", ".rules", ".zip", ".svg"}
TEXT = {".md", ".markdown", ".rst", ".txt", ".adoc"} | (ATTACHMENTS - {".zip"})
RESERVED = re.compile(r"(?i)^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)")
# 只拦截可明确识别的敏感格式，报错时不输出命中内容。
SENSITIVE = re.compile(
    r"-----BEGIN (?:[\w ]+ )?PRIVATE KEY-----|"
    r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|AKIA[A-Z0-9]{16})\b|"
    r"\b(?:https?|ssh)://[^/\s:@]+:[^/\s@]+@|"
    r'''(?im:^\s*["']?(?:password|passwd|api[_-]?key|access[_-]?token|secret[_-]?key)'''
    r'''["']?\s*[:=]\s*["']?[A-Za-z0-9_+/!@.-]{8,})'''
)


def component(value):
    """校验单个目录名，避免路径穿越和 Windows 同名覆盖。"""
    if (not isinstance(value, str) or not value or value.startswith(".")
            or value != value.strip() or value.endswith(".") or RESERVED.search(value)
            or re.search(r'[\x00-\x1f<>:"/\\|?*]', value)):
        raise ValueError(f"无效的文件名或分类名 {value!r}")
    return value


def relative(value):
    """统一仓库内的相对路径，拒绝绝对路径、隐藏目录和上跳。"""
    if not isinstance(value, str):
        raise ValueError("需要相对路径")
    path = PurePosixPath(value.replace("\\", "/"))
    if path.is_absolute() or not path.parts:
        raise ValueError(f"请指定具体文件或子目录 {value!r}")
    for part in path.parts:
        component(part)
    return path.as_posix()


def local_path(value):
    """解析本机路径。在 WSL 中把盘符路径映射到已挂载的 Windows 分区。"""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("缺少目录路径")
    if os.name != "nt" and re.match(r"^[A-Za-z]:[/\\]", value):
        drive = Path("/mnt") / value[0].lower()
        if not drive.is_mount():
            raise ValueError(f"请先挂载磁盘 {drive}，或使用本机绝对路径")
        value = str(drive / value[3:].replace("\\", "/"))
    return Path(value).expanduser()


def safe_path(root, key):
    """逐层拒绝符号链接和目录联接，读写均限制在选定目录内。"""
    path = root
    for part in PurePosixPath(relative(key)).parts:
        path = path / part
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError(f"请排除符号链接或目录联接 {path}")
    if path.resolve() != path:
        raise ValueError(f"路径含重定向 {key}")
    return path


def digest(data):
    """计算原件的 SHA-256，供增量比较和归档后校验。"""
    return hashlib.sha256(data).hexdigest()


def git(repo, *args, optional=False):
    """仅执行本地只读 Git 命令。非 Git 工作区允许缺少版本信息。"""
    if not shutil.which("git"):
        if optional:
            return b""
        raise ValueError("读取 Git 版本需要安装 git")
    result = subprocess.run(
        ["git", "-C", str(repo), "--literal-pathspecs", *args],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if result.returncode:
        if optional:
            return b""
        raise ValueError(result.stderr.decode(errors="replace").strip() or "读取 Git 版本失败")
    return result.stdout


def project_root(repo):
    """优先使用明确给定的项目目录，否则从当前目录识别 Git 根。"""
    if repo:
        root = local_path(repo).resolve(strict=True)
    else:
        top = git(Path.cwd(), "rev-parse", "--show-toplevel", optional=True).decode().strip()
        root = Path(top).resolve() if top else Path.cwd().resolve()
    if not root.is_dir():
        raise ValueError("项目路径应为目录")
    return root


def revision(repo, ref=None):
    """返回来源标签和固定提交。显式版本先解析为提交，以免归档中途切换。"""
    if ref:
        if ref.startswith("-") or not re.fullmatch(r"[\w./+-]+", ref) or ".." in ref:
            raise ValueError("请使用本地分支、标签或提交 ID")
        commit = git(repo, "rev-parse", "--verify", ref + "^{commit}").decode().strip()
        return ref, commit
    branch = git(repo, "symbolic-ref", "--quiet", "--short", "HEAD", optional=True)
    commit = git(repo, "rev-parse", "--verify", "HEAD", optional=True).decode().strip()
    return branch.decode().strip() or commit[:12] or "工作区", commit


def eligible(name, explicit):
    """判断文件类型。指定单个不支持的文件时报错，目录内无关文件跳过。"""
    suffix = PurePosixPath(name).suffix.lower()
    if suffix in DOCUMENTS or (explicit and suffix in ATTACHMENTS):
        return True
    if explicit:
        raise ValueError(f"不支持归档该文件 {name}")
    return False


def disk_files(repo, name):
    """读取工作区选定路径，保留相对于项目根的文件名，忽略隐藏文件。"""
    path = safe_path(repo, name)
    if path.is_file():
        eligible(name, True)
        yield name, path.read_bytes()
        return
    if not path.is_dir():
        raise ValueError(f"找不到源文件或目录 {name}")

    def fail(error):
        """目录不可读时显式中断，避免报告不完整的备份成功。"""
        raise error

    for base, dirs, files in os.walk(path, onerror=fail):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for item in dirs + sorted(files):
            if item.startswith("."):
                continue
            key = (Path(base) / item).relative_to(repo).as_posix()
            source = safe_path(repo, key)
            if item not in dirs and eligible(key, False):
                if not source.is_file():
                    raise ValueError(f"源文件类型异常 {key}")
                yield key, source.read_bytes()


def git_files(repo, name, commit):
    """按对象 ID 读取指定提交中的原件，不切换分支，不依赖工作区文件。"""
    top = git(repo, "rev-parse", "--show-toplevel").decode().strip()
    if Path(top).resolve() != repo:
        raise ValueError("请在 Git 根目录使用 --ref")
    entries = git(repo, "ls-tree", "-r", "-z", commit, "--", name)
    if not entries:
        raise ValueError(f"该提交中找不到 {name}")
    for row in entries.rstrip(b"\0").split(b"\0"):
        meta, raw = row.split(b"\t", 1)
        mode, kind, oid = meta.split()
        key = raw.decode("utf-8")
        if any(part.startswith(".") for part in PurePosixPath(key).parts):
            continue
        if kind != b"blob" or mode not in (b"100644", b"100755"):
            raise ValueError(f"归档不支持链接或子模块 {key}")
        if eligible(key, key == name):
            if relative(key) != key:
                raise ValueError(f"文件名不适合跨平台归档 {key}")
            yield key, git(repo, "cat-file", "blob", oid.decode())


def title_of(name, data):
    """优先读取文档标题，文本含明显密钥格式时拒绝归档。"""
    path = PurePosixPath(name)
    suffix = path.suffix.lower()
    if suffix in TEXT:
        text = data.decode("utf-8-sig")
        if "\x00" in text or SENSITIVE.search(text):
            raise ValueError(f"疑似包含凭据或非文本内容，请先核对并脱敏 {name}")
        if suffix in (".md", ".markdown", ".rst", ".adoc", ".txt"):
            for line in text.splitlines()[:50]:
                if line.startswith(("# ", "= ")):
                    return line[2:].strip()[:120] or path.name
                if suffix == ".rst" and line.strip() and line[0].isalnum():
                    return line.strip()[:120]
    return path.name


def classify(name, title):
    """从文件路径与标题推断类别，调用方可显式指定更合适的分类。"""
    path = name.casefold()
    checks = (
        ("需求", ("requirements", "需求", "产品规格", "prd.")),
        ("设计", ("design", "architecture", "架构", "设计", "decisions/")),
        ("部署与运维", ("deploy", "install", "configuration", "operation", "build_system",
                    "部署", "安装", "运维", "构建", "runbook")),
        ("发布与交付", ("releases/", "delivery", "交付", "发布说明")),
        ("评审与复盘", ("review", "复盘", "审查", "故障", "postmortem")),
        ("模块", ("modules/", "模块")),
        ("接口", ("api", "cli.", "reference/", "backend", "接口")),
        ("测试与性能", ("test", "performance", "测试", "性能")),
        ("技术指南", ("guides/", "guide.", "教程", "指南")),
    )
    for text in (path, title.casefold()):
        for group, keys in checks:
            if any(key in text for key in keys):
                return group
    return "其他资料"


def collect(repo, project, paths, ref, version, topic, category):
    """准备本批原件及元数据。按来源去重，发现同名冲突时整批停止。"""
    label, commit = revision(repo, ref)
    if topic:
        prefix = "技术知识/" + component(topic)
    else:
        prefix = "项目/" + component(project)
    if version:
        component(version)
    if category:
        component(category)
    if ref and topic and not version:
        raise ValueError("从 Git 归档公共专题时请用 --version 指定版本目录")
    if not paths:
        raise ValueError("请选择文件或文档目录")
    prepared = {}
    identity = digest(os.fsencode(os.path.normcase(str(repo))))
    for supplied in paths:
        name = relative(supplied)
        files = git_files(repo, name, commit) if ref else disk_files(repo, name)
        count = 0
        for key, data in files:
            count += 1
            title = title_of(key, data)
            edition = version or label.replace("/", "／")
            if not topic and not version and not ref and (commit or label != "工作区"):
                # 未跟踪的资料可能由其他分支留下，不能直接视为当前版本交付物。
                if not git(repo, "ls-files", "--", key):
                    edition = "工作区"
            folder = prefix if topic and not version else prefix + "/" + component(edition)
            target = relative(folder + "/" + key)
            info = dict(project=project, topic=topic or "", version=edition, source=key,
                        workspace=identity,
                        category=category or classify(key, title), title=title, branch=label,
                        commit=commit, origin="Git" if ref else "工作区", sha256=digest(data))
            if target in prepared and prepared[target][0] != info:
                raise ValueError(f"同一路径对应了不同来源 {target}")
            prepared[target] = info, data
        if not count:
            raise ValueError(f"没有可归档的文档 {name}")
    return prepared
