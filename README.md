# knowledge-archive-skill

维护按项目和版本组织的长期知识库。读者从项目首页就能了解产品、查阅设计、编译部署、完成日常操作或对接 API，无需翻找开发聊天记录和临时文件。项目同步时，Codex 先核对适用的交付内容，在源项目补齐缺失或过时的文档，验证后再归档。知识库可以用 Obsidian 或普通 Markdown 阅读器打开，也能用命令行检索。

示例用法

> 使用 $knowledge-archive 查一下当前项目消息队列的重试要求，列出原文位置，再核对当前实现。

> 使用 $knowledge-archive 刷新当前项目知识库。按本版实际交付能力补齐手册，确认使用者只拿到知识库和发行包就能完成安装与首次使用。

## 安装

需要 Python 3.8 或更新版本。脚本只用标准库，读取本地分支时还需要 Git。以下示例在本仓库根目录执行，适用于 Linux、macOS 和 WSL。

```bash
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir"
ln -s "$PWD/skills/knowledge-archive" "$skills_dir/knowledge-archive"
KB="$skills_dir/knowledge-archive/scripts/kb.py"
```

也可以直接把 `skills/knowledge-archive` 文件夹复制到个人 Skill 目录。保留目录中的 `SKILL.md`、`agents/`、`references/` 和 `scripts/`。打开新的 Codex 会话后可调用 `$knowledge-archive`。脚本可以独立运行。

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

## 先补齐项目交付文档

1. 按[交付文档核对表](skills/knowledge-archive/references/delivery.md)确认项目、版本、读者、交付形态和适用事项。没有命令行入口的项目可略过 CLI。同一份完整手册可以覆盖多项。
2. 将每项对照到正文和具体依据。已有文件只有标题、内容过时、只给出源码路径或只有一次测试结果都需要补写。Codex 在源项目中修订或创建正式文档，逐项核对命令、配置和接口。无法确认的内容要说明缺少什么依据，暂缓发布受影响的交付批次。
3. 预览并核对选择范围、同版本引用和附件。通过后再写入。打开库内的项目首页和实际阅读副本，确认读者能够独立完成任务。

查询和只读检查不会补写或同步。用户限定单个模块、文件或只收录现有资料时遵守指定范围。跨项目的通用笔记单独放入共享专题。

## 从另一个项目开始

切到已有项目后运行。全局参数 `--root`、`--repo`、`--project` 放在子命令前。所有源文件均使用相对项目根的路径。

```bash
cd /work/team-a/service
python3 "$KB" status
items='白皮书,需求,概要设计,详细设计,模块设计,编译,打包,部署,维护,使用说明,API,CLI,测试验收'
python3 "$KB" archive --version v2 --require "$items" docs/delivery
```

把示例版本、事项和路径换成本次交付的实际范围。`--require` 按本次选中的同版原文检查标题和章节是否有正文。缺项、空文档或混用版本时会报错。脚本列出的“待核实”只说明找到了相关章节，步骤是否可用、模块是否完整仍需核实。不要通过删掉适用事项来跳过补写。

确认预览后，用相同参数发布并回读。

```bash
python3 "$KB" archive --version v2 --require "$items" docs/delivery --apply
python3 "$KB" verify
python3 "$KB" search --project-only --version v2
```

不带 `--apply` 时只做预览。源文档补写由 Codex 按技能指引完成。`kb.py` 不修改源项目、不切换分支、不提交 Git 变更。项目同步使用 `--require`，以下低层命令可单独处理指定资料，省略该参数时不检查整套交付内容。

| 用途 | 命令示例 |
| --- | --- |
| 归档一个版本的部署手册 | `python3 "$KB" archive --ref release-2 --version v2 docs/deploy --apply` |
| 指定文档类型 | `python3 "$KB" archive --category 需求 docs/spec.md --apply` |
| 保存公共技术笔记 | `python3 "$KB" archive --topic 数据库 notes/index.md --apply` |
| 查当前项目和共享专题 | `python3 "$KB" search 消息队列 重试` |
| 只查本项目的验收资料 | `python3 "$KB" search --project-only --category 验收` |
| 查 Binary API | `python3 "$KB" search --project-only --category 接口 "Binary API"` |
| 查 CLI 参考 | `python3 "$KB" search --project-only --category 运维 CLI` |
| 只查本项目的部署手册 | `python3 "$KB" search --project-only --category 部署` |
| 查看指定项目和版本 | `python3 "$KB" --project 订单服务 search --version v2 --project-only` |
| 搜索指定公共专题 | `python3 "$KB" search --topic 数据库 索引` |
| 跨项目搜索 | `python3 "$KB" search --all 重试 --limit 8` |
| 按命中行读原文 | `python3 "$KB" read "项目/订单服务/05-部署与运维/部署手册.md" --start 15 --lines 20` |

搜索按标题、源文件名、分类与正文匹配，不区分大小写。多个关键词需全部出现。用 `--category 部署` 可以匹配“部署与运维”。不提供关键词时按范围列出文档。检索给出库内路径、原文行号及来源，用 `read` 可以核对原始段落。

## 打开知识库阅读

在 Obsidian 或支持相对链接的 Markdown 阅读器里打开 `00-知识索引.md`。使用 `--require` 归档后，项目首页增加“按任务查阅”，按版本列出本次核对过的手册入口。各项目只显示已有内容的栏目。文件名取文档一级标题，检索结果保留源文件路径和版本。

```text
00-知识索引.md
项目/
    订单服务/
        00-项目索引.md
        01-需求文档/
            订单服务白皮书.md
            任务队列需求.md
        02-开发设计/
            00-目录.md
            概要设计/
            详细设计/
            模块设计/
                任务队列设计.md
        03-测试验收/
            订单重试测试方案.md
        04-接口与集成/
            Binary API 参考.md
        05-部署与运维/
            用户手册.md
            CLI 操作手册.md
技术知识/
    数据库/
        00-专题索引.md
        索引选择指南.md
.knowledge-archive/
    catalog.json
```

若同一项目同一版本下有 `docs/requirements/queue.md` 和 `docs/design/queue.md`，两篇正文分别存放在需求文档和开发设计。项目首页并列显示对应链接，文末可直接跳转至另一篇。缺少对应文档时不会跨版本配对。

### 收录范围

| 栏目 | 适合保存 | 典型边界 |
| --- | --- | --- |
| 需求文档 | 产品白皮书、产品需求、模块需求、功能范围与约束 | 白皮书说明产品定位和适用边界，单有白皮书不能替代需求说明 |
| 开发设计 | 概要设计、详细设计、模块设计 | 从职责、架构、状态、流程和资源约束等判断。仅位于 `modules/` 不能证明它是设计 |
| 测试验收 | 测试方案、测试计划、用例、验收规范、检查清单 | `tests/` 内也会筛选。正式验收报告要有范围、判定依据和结论。单次测试结果、执行记录、通过数和截图不收录 |
| 接口与集成 | Binary API、GoVPP、REST、SDK、报文协议、集成手册 | `modules/` 和版本发布目录里的 API 参考也放在这里 |
| 部署与运维 | 使用说明、编译、打包、部署、配置、维护、升级、排障、回退 | CLI 及命令行参考归运维 |

工具依据路径、文件名、标题、引言和章节判断。优先预览文档去向，检查被跳过的候选。用途不明确的文档默认跳过，确认后可单独用 `--category 开发设计` 等参数归档。也可使用 `需求`、`设计`、`验收`、`接口`、`运维` 等简称。开发计划、草稿、评审、TODO、交接记录和单次执行结果等过程资料不能通过指定类别纳入。混杂了过程记录的材料应先整理为正式文档。没有符合条件的资料时命令会报错。检索用的 `--category` 支持部分匹配。

- 只收录扩展名为 `.md`、`.markdown` 的 UTF-8 文档。笔记统一使用 `.md`。不归档 PDF、压缩包、图片、配置、源码等附件。正文保留必要的示例代码。
- 普通行内 Markdown 链接会尽量重定位到同版笔记。普通归档遇到未收录的目标时保留文字。交付检查会阻止引用本机文件或缺少同版正文的手册，并提示核对附件、未收录的目录和章节。完成任务所必需的信息应补入正文。外部网址、代码样例保留。阅读副本末尾增加导航。用 `read` 查看时还原源链接和行号。复杂 HTML、引用式链接及第三方插件语法不保证自动重写。
- 隐藏文件跳过，符号链接和不安全路径拒绝写入。文本会检查几种明显的凭据格式，仍需在归档前确认文档适合保存。

### 版本与更新

`--ref` 读取本地 Git 快照。省略时读取磁盘文件，工作区提交号仅表示当时的基线。默认版本取分支名或提交，普通文件夹与未跟踪资料记为“工作区”。使用 `--version` 可以选择特定版本名。保留多个快照时请指定不同版本。

同一来源且内容一致的共享笔记在归档项目目录时会复用。后续仅在项目中更新时，修改内容不会自动写入共享专题。

同一项目目录、分支、来源类型和源路径有唯一已归档版本时，后续归档优先更新已有位置。相同内容不会反复写入。已有未登记的同名文件、手动编辑或索引冲突会阻止覆盖。建议将批注保存为独立笔记。未登记的个人笔记不会自动进入 Skill 的检索范围。

### 整理旧版知识库

旧版目录可以检索和校验。首次采用五类目录前需要显式整理。**整理会处理全部受管项目**。先备份知识库正文、导航和 `.knowledge-archive/catalog.json`，再逐项核对 `organize` 的移出与调整清单。命令根据原文重新分类，移出不符合范围的受管副本，并重建链接和导航。项目源文件、未登记的手写笔记和 Obsidian 设置会保留，共享专题独立于项目分类。

旧版曾跳过测试目录。整理只处理已经登记的资料，无法找回以前跳过的测试验收手册。整理后进入各项目，用 `archive docs/tests docs/modules` 等命令预览并补录对应的正式文档。

```bash
python3 "$KB" verify
python3 "$KB" organize
python3 "$KB" organize --apply
python3 "$KB" verify
```

如果同一项目有多个版本的同源文档，可以为该项目指定主要阅读版本。以下示例将同源的其他版本单列到所属栏目下的“版本参考”，仍能用 `search --version` 找回。只在其他版本中存在的资料仍放入对应的常用栏目。

```bash
python3 "$KB" --project 订单服务 organize --prefer-version v2
python3 "$KB" --project 订单服务 organize --prefer-version v2 --apply
```

清单记录来源、版本、摘要及恢复原始链接所需的信息。请保留隐藏目录 `.knowledge-archive/` 及其中的清单。同一台机器会用目录锁协调写入，遇到常规文件写入失败时尝试回退。避免多台机器同时写入同一个同步库。进程异常时先核实是否仍有写入任务和未同步文件，再处理残留的 `.knowledge-archive/write.lock` 并执行 `verify`。

## 本地测试

```bash
python3 -B -m unittest discover -s tests -v
```

测试在临时目录构造多项目、Git 快照和旧版库，覆盖五类筛选、交付缺项与补写后发布、任务导航、测试与单次结果的区分、关联阅读、增量更新、原文恢复、用户文件保护及失败回退。
