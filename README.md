# knowledge-archive-skill

把项目资料与通用技术笔记保存在一个普通文件夹里。Codex 开发时可以按项目、版本和关键词找回需求依据，文档完成后也能在当次任务中归档。知识库可以用 Obsidian 打开，命令行检索无需启动笔记应用。

示例用法

> 使用 $knowledge-archive 查一下当前项目消息队列的重试要求，列出原文位置，再核对当前实现。

> 把这次确认的需求、设计和部署指南归档到当前项目，把可复用的数据库笔记归入“数据库”专题。

## 安装

需要 Python 3.8 或更新版本。脚本只用标准库，读取本地分支时还需要 Git。以下示例在本仓库根目录执行，适用于 Linux、macOS 和 WSL。

```bash
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir"
ln -s "$PWD/skills/knowledge-archive" "$skills_dir/knowledge-archive"
KB="$skills_dir/knowledge-archive/scripts/kb.py"
```

也可以直接把 `skills/knowledge-archive` 文件夹复制到个人 Skill 目录。保留目录中的 `SKILL.md`、`agents/` 和 `scripts/`。打开新的 Codex 会话后可调用 `$knowledge-archive`。脚本可以独立运行。

## 个人配置

在用户主目录创建 `~/.config/knowledge-archive/config.json`，填写自己的路径。只需要 `root`。下例同时演示如何给两个同名工程设置别名，并仅为其中一个启用任务内自动归档。

```json
{
    "root": "/data/my-knowledge",
    "projects": {
        "/work/team-a/service": {
            "name": "订单服务",
            "auto_archive": true
        },
        "/work/team-b/service": {
            "name": "通知服务"
        }
    }
}
```

- 库目录要在源项目之外。Windows 盘符路径可以写成 `D:/Notes/MyVault`，WSL 也能直接使用已挂载的 `/mnt/d/Notes/MyVault`。
- 未配置别名时取 Git 根目录名或当前普通目录名。Git 子目录中也可以查库。普通文件夹可用 `--repo /目录` 明确根目录。不同位置的同名项目会提示确认别名。
- 配置路径可由环境变量 `KNOWLEDGE_ARCHIVE_CONFIG` 指定。库路径按 `--root`、`KNOWLEDGE_ARCHIVE_ROOT`、个人配置的顺序取值。临时改库时关闭自动归档偏好。
- `auto_archive` 是给 Skill 的任务内偏好，默认关闭。启用后，Skill 在已获授权的任务中归档刚完成的正式文档。用户当次指示优先。没有常驻进程、定时任务或目录监听。
- 脚本只向本地目录写入。同步软件如何上传和共享文件取决于该目录的设置。个人配置、清单及项目资料请留在本仓库之外。

## 从另一个项目开始

切到已有项目后运行。全局参数 `--root`、`--repo`、`--project` 放在子命令前。所有源文件均使用相对项目根的路径。

```bash
cd /work/team-a/service
python3 "$KB" status
python3 "$KB" archive docs
python3 "$KB" archive docs --apply
python3 "$KB" verify
```

不带 `--apply` 的归档只做预览。命令不切换分支、不修改项目或提交 Git 变更。

| 用途 | 命令示例 |
| --- | --- |
| 归档一个版本的部署手册 | `python3 "$KB" archive --ref release-2 --version v2 docs/deploy --apply` |
| 指定文档类型 | `python3 "$KB" archive --category 需求 docs/spec.md --apply` |
| 保存公共专题和附件 | `python3 "$KB" archive --topic 数据库 notes/index.md notes/index.pdf examples/demo.c --apply` |
| 查当前项目和共享专题 | `python3 "$KB" search 消息队列 重试` |
| 只查本项目的部署手册 | `python3 "$KB" search --project-only --category 部署` |
| 查看指定项目和版本 | `python3 "$KB" --project 订单服务 search --version v2 --project-only` |
| 搜索指定公共专题 | `python3 "$KB" search --topic 数据库 索引` |
| 跨项目搜索 | `python3 "$KB" search --all 重试 --limit 8` |
| 按命中行读原文 | `python3 "$KB" read "项目/订单服务/v2/docs/deploy/setup.md" --start 15 --lines 20` |

搜索使用不区分大小写的子串匹配，多个关键词须全部出现。标题和文件名优先，同等条件下当前分支优先。中英文都可检索。分类可以给出部分名称。没有关键词时列出相应范围的文档。文本结果带原始行号，二进制文件按文件名、路径和分类检索。用 `read` 读取清单中的确切路径，二进制附件返回本地位置。

## 库内布局

```text
00-知识索引.md
项目/
    订单服务/
        00-项目索引.md
        v2/docs/deploy/setup.md
        main/docs/design/queue.md
        工作区/docs/spec.md
技术知识/
    数据库/
        00-专题索引.md
        notes/index.md
        notes/index.pdf
        examples/demo.c
.knowledge-archive/
    catalog.json
```

每个项目的原件按版本及源路径保存。索引按需求、设计、模块、部署与运维、接口、发布与交付等类别分组，相关的项目和专题彼此链接。清单记录来源、基线提交、归档日期、分类、文件摘要和本机目录指纹。共享专题可由各项目查询，请只放适合该范围的资料。

### 版本和更新

- `--ref` 读取本地 Git 快照，省略时读取磁盘文件。工作区的提交号只表示基线。默认版本取分支或提交，分支名中的斜杠在目录名中写成全角斜杠。普通目录及未跟踪资料默认放入“工作区”。
- 同一项目目录、分支、读取方式和源路径的原件有唯一已归档位置时，后续更新会沿用该位置，首次提交后也不会另建一份。显式 `--version` 优先。需要同时保留工作区与同名分支快照时，为两者选择不同版本名。
- 目录批量收集 Markdown、RST、AsciiDoc、TXT、PDF、DOCX、PPTX、XLSX 和常见图片。代码示例、JSON、CSV、HTML、ZIP 等需要逐个指定文件名。文本按 UTF-8 读取。隐藏文件跳过，链接和非法文件名拒绝写入。不会跟随文内链接复制额外文件。
- 原件按字节保存。原文引用的其他文档需一起归档，指向未归档代码的链接仍需回到源项目查看。脚本不解压交付包，也不解析 PDF 或 Office 正文。明显凭据格式会触发文本检查，归档前仍需人工核对附件和敏感内容。
- 内容一致时跳过，变更时核对旧摘要。已有未托管文件、手写修改或索引冲突会阻止覆盖。请把个人批注保存在独立笔记中。手写文件不会自动进入检索清单。源文件删除不会连带删除已归档资料。
- 同一台机器使用目录锁避免并发写入，按文件原子替换，常规写入失败会尝试回退。不要同时从多台机器修改同一个同步库。遇到进程异常先运行 `verify`，确认没有写入任务后再处理残留的 `.knowledge-archive/write.lock`。请保留隐藏目录及目录内的清单。
- 这种归档保留每个版本的最近一份，独立历史快照请另用版本名或外部备份。技术笔记仅用于提供依据，具体行为仍需核对当前项目代码和测试。

## 本地测试

```bash
python3 -B -m unittest discover -s tests -v
```

测试在临时目录内创建两个项目、Git 分支和独立知识库，涵盖冲突保护、增量更新、原文定位、跨项目检索、锁与写入失败回退。
