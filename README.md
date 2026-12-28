# knowledge-archive-skill

本仓库提供两个可以单独使用的 Codex 技能。`project-docs` 维护本地项目文档和索引，`knowledge-archive` 将核实过的正文同步到知识库。日常更新时，同一篇文档在本地和库内各保留一份最新正文。

| 用途 | 入口 | 交付结果 |
| --- | --- | --- |
| 编写、补全、重构或只读评审 | [`$project-docs`](skills/project-docs/SKILL.md) | 源项目中的正式文档，或带有章节位置和依据的评审意见 |
| 查询、同步与整理知识库 | [`$knowledge-archive`](skills/knowledge-archive/SKILL.md) | 可用 Obsidian 或普通 Markdown 阅读器查阅的文档库，支持命令行检索 |

## 调用示例

> 使用 $project-docs 把报表模块的功能简介补成设计文档。请结合当前版本解释重复提交、队列满和服务重启时会发生什么。

> 使用 $project-docs 对照 v1 和 v2 两个发布版本，更新使用手册和升级说明，保留旧版本仍需使用的入口。

> 使用 $project-docs 只读评审本版交付手册。按影响列出读者无法完成的任务、章节位置和判断依据。

> 使用 $project-docs 把白皮书独立写给使用者，合并同版项目需求与产品需求，保留每条验收条件。补齐用户手册，说明怎样设置、查看结果和恢复，逐项解释配置的用途。

> 使用 $project-docs 分开写面向客户的功能白皮书和内部立项研究。检查关闭可选功能后的客户价值，按实际采购类别核对市场规模、重叠关系、来源和立项建议。

> 使用 $knowledge-archive 查一下当前项目消息队列的重试要求，列出原文位置，再核对当前实现。

> 使用 $project-docs 核实本版交付能力并补齐手册，完成后使用 $knowledge-archive 同步到项目知识库。确认读者只拿到知识库和发行包就能完成安装与首次使用。

## 安装

需要 Python 3.8 或更新版本。脚本只用标准库，读取本地分支时还需要 Git。以下示例在本仓库根目录执行，适用于 Linux、macOS 和 WSL。

```bash
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir"
for skill in project-docs knowledge-archive
do
    if [ ! -e "$skills_dir/$skill" ] && [ ! -L "$skills_dir/$skill" ]
    then
        ln -s "$PWD/skills/$skill" "$skills_dir/$skill"
    fi
done
KB="$skills_dir/knowledge-archive/scripts/kb.py"
```

上面的命令保留已安装的同名目录或链接。也可以只将 `skills/project-docs` 或 `skills/knowledge-archive` 完整复制到个人技能目录。打开新的 Codex 会话后即可调用。仅写作和评审时无需配置知识库。

## 项目文档编写规范

技术文档默认面向具备本领域专业基础的读者。直接使用 TCP、IP、VLAN 等常用术语，项目特有或容易混淆的概念首次出现时说明适用范围。用具体场景说明执行组件、判断条件、动作和结果，正文、表格、流程图统一用词。详见[语言与版式](skills/project-docs/references/structure.md#语言与版式)。

先按[文档组织和格式](skills/project-docs/references/structure.md)确定读者、版本、入口和篇章关系，再按任务选择具体规范。

| 文档 | 主要检查内容 |
| --- | --- |
| [产品白皮书](skills/project-docs/references/product.md#产品白皮书) | 以功能、选择、实际效果和限制为主，客户无需查阅内部设计或技术选型 |
| [立项调研与市场分析](skills/project-docs/references/market.md) | 按需独立成篇，按采购替代关系划分市场，核查来源、统计范围及重叠，说明方案和验证条件 |
| [统一需求规格](skills/project-docs/references/product.md#需求规格) | 同版项目需求与产品需求共用完整正文，保留编号、子条款、例外与验收条件 |
| [用户手册](skills/project-docs/references/guides.md#用户手册) | 面向实际使用者，按任务说明配置、操作、查看、验证和恢复，提供[逐项配置说明](skills/project-docs/references/guides.md#逐项配置说明) |
| [概要、详细及模块设计](skills/project-docs/references/design.md) | 概要和详细设计分别画出端到端与跨模块流程。多模块系统按职责拆分分册，逐篇核对流程图、步骤、核心函数、主要数据结构和异常恢复。参见[完整模块示例](skills/project-docs/references/module-example.md) |
| [测试、验收和项目记录](skills/project-docs/references/acceptance.md) | 覆盖、方法、预期、证据和结论。区分交付材料与开发过程记录 |
| [接口和命令参考](skills/project-docs/references/interfaces.md) | API、协议、SDK、配置、CLI 的调用条件、输入输出与失败语义 |
| [编译、打包、部署与运维](skills/project-docs/references/guides.md) | 按平台和角色从准备材料到验证结果、处理失败与回退 |

### 按变更更新与复核

[版本取证与复核方法](skills/project-docs/references/revision.md)区分主题、工作区、分支和发布版本。核对时，先逐项检查现有说法，再从本版可用功能反查遗漏，最后沿读者入口验证结果。产品定位或用语变化时，用[同一条业务路径](skills/project-docs/references/revision.md#从一项产品决定查到所有受影响的文档)复核需求、图表、各模块、公开设置和验收判据。这一做法参考了 OpenAI 的 [docs-sync](https://github.com/openai/openai-agents-js/blob/main/.agents/skills/docs-sync/SKILL.md) 和 Microsoft 的 [doc-writer](https://github.com/microsoft/vscode-docs/blob/main/.github/skills/doc-writer/SKILL.md)。

[同一主题的四种写法](skills/project-docs/references/structure.md#同一个主题四种读者任务)参考了 GitHub 的 [documentation-writer](https://github.com/github/awesome-copilot/blob/main/skills/documentation-writer/SKILL.md)。[架构说明](skills/project-docs/references/design.md#怎样让架构说明可用于开发)借鉴 [document-architecture](https://github.com/soderlind/skills/blob/main/skills/document-architecture/SKILL.md) 对系统边界和关键约束的检查。[独立阅读检查](skills/project-docs/references/revision.md#只给读者交付物再读一遍)参考 Anthropic 的 [doc-coauthoring](https://github.com/anthropics/skills/blob/main/skills/doc-coauthoring/SKILL.md)。这些技能供了解编写方法，使用本仓库时无需另行安装。

### 检查文档链接和导航

在要检查的项目根目录运行以下命令。这里沿用安装步骤定义的 `skills_dir`，按实际情况替换文档路径。

```bash
python3 -B "$skills_dir/project-docs/scripts/check_docs.py" README.md docs
python3 -B "$skills_dir/project-docs/scripts/check_docs.py" --entry README.md docs
```

第一条只读检查 Markdown 的行内链接、同页定义的引用式链接、常见标题锚点和代码围栏。第二条还会列出从首页沿所选文档无法到达的页面。多入口、站点侧栏与检查范围的处理方法见[检查结果判读](skills/project-docs/references/revision.md#用脚本复核文档入口)。

## 知识库个人配置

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
- `auto_archive` 是给 Skill 的任务内偏好，默认关闭。用户或项目协作约定已授权直接同步时，Skill 在当前任务内更新对应的正式文档。用户当次指示优先。没有常驻进程、定时任务或目录监听。
- 脚本只向本地目录写入。同步软件如何上传和共享文件取决于该目录的设置。个人配置、清单及项目资料请留在本仓库之外。

## 先补齐项目交付文档

1. 按[交付文档核对表](skills/knowledge-archive/references/delivery.md)确认项目、版本、读者、交付形态和适用事项。整套产品文档应有独立白皮书、统一需求规格和用户手册。编译与部署等内容可合订。没有命令行入口的项目可略过 CLI。
2. 将每项对照到正文和具体依据。已有文件只有标题、内容过时、只给出源码路径或只有一次测试结果都需要补写。Codex 在源项目中修订或创建正式文档，逐项核对命令、配置和接口。无法确认的内容要说明缺少什么依据，暂缓发布受影响的交付批次。
3. 预览并核对选择范围、同版本引用和附件。通过后再写入。打开库内的项目首页和实际阅读副本，确认读者能够独立完成任务。

查询和只读检查不会补写或同步。用户限定单个模块、文件或只收录现有资料时遵守指定范围。跨项目的通用笔记单独放入共享专题。

## 本地文档直接同步

本地项目的正式正文兼作知识库备份。新增、变更、修复或移除功能时，先更新原文、图表、示例和索引。核对库内版本，合并仍适用的改动。预览只应包含本项目受影响的文档和必要的链接、目录变更。以下示例更新一份已归档的手册。

```bash
python3 "$KB" archive --latest docs/用户手册.md
python3 "$KB" archive --latest docs/用户手册.md --apply
python3 "$KB" verify
python3 "$KB" archive --latest docs/用户手册.md
```

从知识库首页检查正文和链接。最后一次预览应显示零新增、零更新，而且没有跳过目标文档。首次收录、整套交付或变更交付范围时，按下节示例选择 `--require` 事项。

## 从另一个项目开始

切到已有项目后运行。全局参数 `--root`、`--repo`、`--project` 放在子命令前。所有源文件均使用相对项目根的路径。

```bash
cd /work/team-a/service
python3 "$KB" status
items='白皮书,需求,用户手册,概要设计,详细设计,模块设计,编译,打包,部署,维护,API,CLI,测试验收'
python3 "$KB" archive --latest --version v2 --require "$items" docs/delivery
```

把示例版本、事项和路径换成本次交付的实际范围。`--require` 按本次选中的同版原文检查标题和章节是否有正文。缺项、空文档或混用版本时会报错。脚本列出的“待核实”只说明找到了相关章节，步骤是否可用、模块是否完整仍需核实。不要通过删掉适用事项来跳过补写。

- `项目需求` 和 `产品需求` 都指向 `需求`。检查拒绝同篇兼作白皮书与规格，也会提示同版重复的项目级需求入口。合并时优先复用已归档源路径。模块细节可另行收录。
- `用户手册` 单独检查手册入口及配置和查看方式的正文线索。`使用说明` 仍可用于单独核对快速入门等短指南。逐项核对本版所有公开设置的作用、默认值、范围、修改影响和查看方法。配置参考另成分册时，随同版手册一起归档，从手册链接到对应条目。

正式[立项研究](skills/knowledge-archive/references/delivery.md#立项研究与市场分析)仅在明确选入时单独核对，仍放在“需求文档”。内部研究与白皮书、项目规格分开。研究不是常规交付的必选项。先确认目标库读者有权阅读，再按实际文件预览。`--require` 核对交付事项，选入的其他合格文件也会归档。

```bash
python3 "$KB" archive --latest --version v2 --require 立项研究 docs/market-analysis.md
```

确认每批预览后，用对应的相同参数加 `--apply` 发布并回读。下例对应前面的常规交付。

```bash
python3 "$KB" archive --latest --version v2 --require "$items" docs/delivery --apply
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
            订单服务产品需求规格.md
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
            配置参考.md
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
| 需求文档 | 产品白皮书、统一需求规格、模块需求、可选的内部立项研究 | 白皮书回答是否适用。规格直接提供完整要求和验收条件，不能只引用库外的项目需求 |
| 开发设计 | 概要设计、详细设计、模块设计 | 入库前逐篇核对[开发设计内容](skills/knowledge-archive/references/delivery.md#开发设计检查)，检查图、流程、函数和结构体能否相互印证。仅位于 `modules/` 不能证明它是设计 |
| 测试验收 | 测试方案、测试计划、用例、验收规范、检查清单 | `tests/` 内也会筛选。正式验收报告要有范围、判定依据和结论。单次测试结果、执行记录、通过数和截图不收录 |
| 接口与集成 | Binary API、GoVPP、REST、SDK、报文协议、集成手册 | `modules/` 和版本发布目录里的 API 参考也放在这里 |
| 部署与运维 | 用户手册、配置参考、编译、打包、部署、维护、升级、排障、回退 | CLI 参考归运维，单独的命令清单不能替代用户手册 |

工具依据路径、文件名、标题、引言和章节判断。优先预览文档去向，检查被跳过的候选。用途不明确的文档默认跳过，确认后可单独用 `--category 开发设计` 等参数归档。也可使用 `需求`、`设计`、`验收`、`接口`、`运维` 等简称。开发计划、草稿、评审、TODO、交接记录和单次执行结果等过程资料不能通过指定类别纳入。混杂了过程记录的材料应先整理为正式文档。没有符合条件的资料时命令会报错。检索用的 `--category` 支持部分匹配。

- 只收录扩展名为 `.md`、`.markdown` 的 UTF-8 文档。笔记统一使用 `.md`。不归档 PDF、压缩包、图片、配置、源码等附件。正文保留必要的示例代码。
- 普通行内 Markdown 链接会尽量重定位到同版笔记。普通归档遇到未收录的目标时保留文字。交付检查会阻止引用本机文件或缺少同版正文的手册，并提示核对附件、未收录的目录和章节。完成任务所必需的信息应补入正文。外部网址、代码样例保留。阅读副本末尾增加导航。用 `read` 查看时还原源链接和行号。复杂 HTML、引用式链接及第三方插件语法不保证自动重写。
- 隐藏文件跳过，符号链接和不安全路径拒绝写入。文本会检查几种明显的凭据格式，仍需在归档前确认文档适合保存。

### 版本与更新

- **日常同步**使用 `archive --latest`，按项目和源路径更新唯一条目。省略 `--version` 时沿用已有条目的版本，新文档默认为“工作区”。版本升级时显式指定已核实的版本。数字版本回退、同源多版本、个人批注等冲突会阻止更新。历史变更通过 Git 追溯。
- **文件改名**后先修复引用，再用 `archive --latest --rename docs/旧名.md docs/新名.md docs/新名.md docs/引用文档.md` 预览。`--rename` 的两个参数指定映射，后面的路径指定本批源文件。核对后加 `--apply`。仅标题相似不能证明两篇文档相同。
- **历史快照和共享专题**分别使用 `--ref` 和 `--topic`，均不与 `--latest` 组合。

不选 `--latest` 时，`--ref` 读取本地 Git 快照。省略时读取磁盘文件，工作区提交号仅表示当时的基线。默认版本取分支名或提交，普通文件夹与未跟踪资料记为“工作区”。使用 `--version` 可以选择特定版本名。保留多个快照时请指定不同版本。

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

测试覆盖编写规范的内部链接和 Markdown 检查工具，并在临时目录构造多项目、Git 快照和旧版库，覆盖五类筛选、内部研究的选入与排除、交付缺项与补写后发布、任务导航、测试与单次结果的区分、关联阅读、增量更新、原文恢复、用户文件保护及失败回退。
