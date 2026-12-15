# knowledge-archive-skill

把正式 Markdown 文档整理成按项目和专题阅读的个人知识库。Codex 开发时可以按项目、版本和关键词找回需求依据，文档完成后也能在当次任务中归档。知识库可以用 Obsidian 打开，命令行检索无需启动笔记应用。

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
| 保存公共技术笔记 | `python3 "$KB" archive --topic 数据库 notes/index.md --apply` |
| 查当前项目和共享专题 | `python3 "$KB" search 消息队列 重试` |
| 只查本项目的部署手册 | `python3 "$KB" search --project-only --category 部署` |
| 查看指定项目和版本 | `python3 "$KB" --project 订单服务 search --version v2 --project-only` |
| 搜索指定公共专题 | `python3 "$KB" search --topic 数据库 索引` |
| 跨项目搜索 | `python3 "$KB" search --all 重试 --limit 8` |
| 按命中行读原文 | `python3 "$KB" read "项目/订单服务/05-部署与运维/部署手册.md" --start 15 --lines 20` |

搜索按标题、源文件名、分类与正文匹配，不区分大小写。多个关键词需全部出现。用 `--category 部署` 可以匹配“部署与运维”。不提供关键词时按范围列出文档。检索给出库内路径、原文行号及来源，用 `read` 可以核对原始段落。

## 打开知识库阅读

在 Obsidian 中打开知识库根目录，从 `00-知识索引.md` 进入。也可使用支持相对链接的 Markdown 阅读器。首页直接链接项目概览、模块对照、部署和交付等常用栏目，项目首页列出常用资料和当前存在的栏目。

```text
00-知识索引.md
项目/
    订单服务/
        00-项目索引.md
        01-项目概览/
            总体架构.md
        02-模块需求与设计/
            00-目录.md
            任务队列/
                需求.md
                设计.md
        03-模块专题/
        04-接口与集成/
        05-部署与运维/
        06-发布与交付/
        07-方案与决策/
        90-版本参考/
技术知识/
    数据库/
        00-专题索引.md
        索引选择指南.md
.knowledge-archive/
    catalog.json
```

项目的源文件 `docs/requirements/queue.md` 和 `docs/design/queue.md` 如果属于同一版本，分别以“任务队列 · 需求”和“任务队列 · 设计”为标题，会放到同一个模块目录。打开模块索引即可并排查阅，也能从笔记末尾直接切换。文件名根据一级标题生成，保留原始路径供开发时检索。

### 收录范围

- 只收录扩展名为 `.md`、`.markdown` 的 UTF-8 文档。输出的笔记统一采用 `.md`。PDF、压缩包、图片、配置示例、源码等附件不会写入库内。Markdown 中的示例代码块会保留。
- 按目录、文件名和文档标题排除评审、审计和测试资料。英文按单词匹配，例如 `review/`、`tests/`、`module_review.md` 和 `testing.md` 会跳过。可识别 `APIReview.md` 等驼峰命名、Markdown 标题及单行 YAML `title`。普通的 `overview.md`、`preview.md` 仍然可以归档。正文提到测试不会让整篇需求或设计被排除。
- 普通行内 Markdown 链接会尽量重定位到同版笔记。目标未归档时保留文字。外部网址、代码样例保留。阅读副本末尾增加导航。用 `read` 查看时还原源链接和行号。复杂 HTML、引用式链接及第三方插件语法不保证自动重写。
- 隐藏文件跳过，符号链接和不安全路径拒绝写入。文本会检查几种明显的凭据格式，仍需在归档前确认文档适合保存。

### 版本与更新

`--ref` 读取本地 Git 快照。省略时读取磁盘文件，工作区提交号仅表示当时的基线。默认版本取分支名或提交，普通文件夹与未跟踪资料记为“工作区”。使用 `--version` 可以选择特定版本名。保留多个快照时请指定不同版本。

同一来源且内容一致的共享笔记在归档项目目录时会复用。后续仅在项目中更新时，修改内容不会自动写入共享专题。

同一项目目录、分支、来源类型和源路径有唯一已归档版本时，后续归档优先更新已有位置。相同内容不会反复写入。已有未登记的同名文件、手动编辑或索引冲突会阻止覆盖。建议将批注保存为独立笔记。未登记的个人笔记不会自动进入 Skill 的检索范围。

### 整理旧版知识库

普通归档不会隐式清理旧库。先备份并核对预览，再执行整理。**整理针对整个知识库**，包括所有受管的项目和技术专题。会移出非 Markdown、评审和测试副本，重建阅读目录、链接和导航。项目源文件、未登记的手写笔记和 Obsidian 设置会保留。

```bash
python3 "$KB" verify
python3 "$KB" organize
python3 "$KB" organize --apply
python3 "$KB" verify
```

如果同一项目有多个版本的同源文档，可以为该项目指定主要阅读版本。以下示例将同源的其他版本单列到“版本参考”，仍能用 `search --version` 找回。只在其他版本中存在的资料仍放入对应的常用栏目。

```bash
python3 "$KB" --project 订单服务 organize --prefer-version v2
python3 "$KB" --project 订单服务 organize --prefer-version v2 --apply
```

清单记录来源、版本、摘要及恢复原始链接所需的信息。请保留隐藏目录 `.knowledge-archive/` 及其中的清单。同一台机器会用目录锁协调写入，遇到常规文件写入失败时尝试回退。避免多台机器同时写入同一个同步库。进程异常时先核实是否仍有写入任务和未同步文件，再处理残留的 `.knowledge-archive/write.lock` 并执行 `verify`。

## 本地测试

```bash
python3 -B -m unittest discover -s tests -v
```

测试在临时目录构造多项目、Git 快照和旧版库，覆盖范围过滤、关联阅读、增量更新、原文恢复、用户文件保护及失败回退。
