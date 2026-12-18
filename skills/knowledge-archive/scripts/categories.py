"""项目文档按用途归入五类。共享专题单独保存，不参与项目分类。"""

import re
from pathlib import PurePosixPath


REQUIREMENTS = "需求文档"
DESIGN = "开发设计"
ACCEPTANCE = "测试验收"
INTEGRATION = "接口与集成"
OPERATIONS = "部署与运维"
FOLDERS = {name: f"{i:02d}-{name}" for i, name in enumerate(
    (REQUIREMENTS, DESIGN, ACCEPTANCE, INTEGRATION, OPERATIONS), 1)}
ALIASES = {"需求": REQUIREMENTS, "白皮书": REQUIREMENTS, "设计": DESIGN,
           "测试": ACCEPTANCE, "验收": ACCEPTANCE, "接口": INTEGRATION, "集成": INTEGRATION,
           "API": INTEGRATION, "CLI": OPERATIONS, "运维": OPERATIONS, "部署": OPERATIONS,
           "维护": OPERATIONS, "编译": OPERATIONS, "使用说明": OPERATIONS}

CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
# 在读取正文前排除评审和执行产物。不能跳过整个 tests 目录，其中也可能有正式测试方案。
EXCLUDED = re.compile(
    r"(?<![a-z])(?:reviews?|reviewing|audits?|testdata|pytest|(?:test|benchmark|validation|"
    r"verification|regression|coverage|e2e|perf)[ _-]*(?:reports?|results?|outputs?|logs?|runs?|"
    r"receipts?|evidence)|test[ _-]*coverage|todos?|changelogs?|postmortems?)(?![a-z])|"
    r"评审|审查|审计|复查|核对报告|待办|任务索引|变更日志|同步记录|进度流水|工作日志|"
    r"(?:测试|验证|回归|实测|压测|运行|复测|联调|自测|单测|验收)(?:结果|记录|回执|日志|小结|总结|截图|数据汇总)|"
    r"(?:测试|验证|回归|实测|压测|运行|复测|联调|自测|单测)报告", re.I)
# 工作过程可能出现在正式目录里。优先按文件自身的用途过滤，不因正文引用开发历史而排除整篇。
PROCESS = re.compile(
    r"草稿|草案|初稿|讨论稿|临时方案|开会记录|会议记录|访谈记录|研发计划|开发计划|开发日志|开发记录|进度报告|"
    r"实施记录|阶段总结|迭代总结|排查记录|修复过程|问题跟踪|交接记录|联调纪要|任务拆解|实施计划|"
    r"(?<![a-z])(?:drafts?|wip|work in progress|work ?logs?|dev ?logs?|development plan|"
    r"implementation plan|roadmap|sprint notes|status update|meeting notes|handoff notes)(?![a-z])")
WHITEPAPER = re.compile(r"白皮书|(?<![a-z])white ?papers?(?![a-z])")
# 仅从篇名和文件名识别立项研究。功能名含“市场分析”的手册和模块设计按原用途分类。
RESEARCH = re.compile(
    r"立项(?:调研|研究)|市场(?:调研|研究|分析)|(?<![a-z])market (?:research|analysis)(?![a-z])")
MARKET_REPORT = re.compile(r"\bmarket (?:research|analysis) report\b")
RESEARCH_NOTES = re.compile(
    r"笔记|纪要|访谈|调研记录|原始记录|问卷|调研提纲|调研计划|"
    r"\b(?:notes?|interviews?|questionnaires?|transcripts?|research plan)\b")
MANUAL = re.compile(r"用户手册|用户指南|使用手册|(?<![a-z])user (?:manual|guide)(?![a-z])")
USAGE = re.compile(
    MANUAL.pattern + r"|使用说明|使用指南|操作手册|快速上手|快速入门|入门指南|"
    r"(?<![a-z])(?:usage|quick ?start|getting started)(?![a-z])")
# 单词边界只限制英文字母，中文与英文术语相邻时仍可识别。
PLAN = re.compile(
    r"(?<![a-z])(?:tests?|testing|acceptance|validation|regression|qa|e2e)[ -]*"
    r"(?:plans?|specs?|cases?|suites?|strateg(?:y|ies)|guides?|checklists?|criteria|procedures?|matrix|manual)(?![a-z])|"
    r"(?:测试|验收|联测|回归|联调|验证|压测|自测)(?:与验收|及验收)?(?:计划|方案|标准|策略|规范|用例|步骤|流程|手册|指南|清单|矩阵|方法|条件|规程)|"
    r"测试验收文档|验收口径|通过标准|验收准则|验收要求|上线检查清单|联调与回退|验收大纲|测试大纲|验收场景|测试场景")
RESULT = re.compile(
    r"(?<![a-z])(?:passed|failed|results?|reports?|receipts?|retrospective|completion|project sync)(?![a-z])|"
    r"实测(?:说明|数据|结论)|复验记录|跑测|本次(?:实测|回归|测试|验证)|通过率|补测|测试结论|执行结果|执行记录|"
    r"完成情况|整改记录|覆盖率报告|修复记录|问题复盘|工作进展|结果说明|执行汇总|验收小结|单次运行|项目同步|"
    r"本周同步|周报|日报|会议纪要|例会记录|(?<![a-z])(?:weekly|meeting notes|minutes)(?![a-z])")
TEST = re.compile(r"(?<![a-z])(?:tests?|testing|verification|validation|acceptance|benchmarks?|e2e)(?![a-z])|测试|验收|回归|复验|实测|压测|自测|单测|性能基准")
CLI = re.compile(r"(?<![a-z])cli(?![a-z])|命令行|命令参考")
API = re.compile(r"(?<![a-z])(?:api[s]?|openapi|binapi|govpp|rest|sdk|webhooks?|integration|syslog)(?![a-z])|"
                 r"接口(?:参考|手册|规范|文档|契约|清单|说明|与集成)|(?:后端|系统|开发|外部|服务)集成|接入手册|对接手册|集成指南|通信协议|传输协议|协议规范|传输安全规范|配置下发|资源接口|集成文档|对接文档|控制面能力矩阵")
REQ = re.compile(r"(?<![a-z])(?:requirements?|prd|srs)(?![a-z])|需求|产品规格")
SPEC = re.compile(r"(?<![a-z])(?:designs?|architecture|hld|lld)(?![a-z])|设计|架构")
OPS = re.compile(
    r"(?<![a-z])(?:deploy(?:ment)?|install(?:ation)?|operations?|ops|runbooks?|configuration|"
    r"build|setup|administration|maintenance|upgrade|troubleshooting|commands?|user (?:guide|manual))(?![a-z])|"
    r"部署|安装|编译|构建|打包|运维|维护|值班|排障|排查|直连恢复|升级|配置参考|配置项说明|发布手册|交付手册|操作指南|现场判定|诊断|配置选择|"
    r"(?:操作|使用|用户|维护|配置|管理)(?:手册|指南|说明)|备份与恢复|容量规划|启停与释放|资源监控|就绪判断|发布与回退|发布、装载与撤回|故障处理|配置与匹配")


def words(text):
    """统一驼峰和常见文件名分隔符，避免把 client、preview 误判为 CLI 或评审。"""
    return re.sub(r"[._/\s-]+", " ", CAMEL.sub(" ", text)).casefold().strip()


def excluded(text):
    """按原文及驼峰拆分后的名称拦截明确禁止归档的文档。"""
    return bool(EXCLUDED.search(text) or EXCLUDED.search(words(text)))


def canonical(value):
    """解析人工指定的项目类别。仅允许五类及其简称，拒绝新增兜底目录。"""
    name = ALIASES.get(value, value)
    if name not in FOLDERS:
        raise ValueError("项目类别限于 " + "、".join(FOLDERS))
    return name


def outline(body):
    """读取正文小标题和引言，忽略代码样例，避免把示例输出当作整篇的用途。"""
    headings = []
    intro = []
    fence = ""
    for line in body.decode("utf-8-sig").splitlines():
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if marker:
            if not fence:
                fence = marker[1]
            elif marker[1].startswith(fence):
                fence = ""
        elif not fence:
            if re.match(r"^ {0,3}#{2,6}\s+", line):
                headings.append(line.strip("# ")[:160])
            elif not headings and line and not line.startswith(("#", "|", "    ")) and len(intro) < 3:
                intro.append(line[:180])
    return words(" ".join(headings)), words(" ".join(intro))


def result_summary(intro, sections):
    """识别标题未说明用途、正文只有单次执行信息的页面。"""
    result = re.search(
        r"本次(?:测试|实测|回归|验证|复测)|本轮(?:验证|测试|回放)|测试结果|实测结果|(?:通过|失败)数|"
        r"通过\s*\d+\s*(?:项|条|例)|\d+\s*(?:passed|failed|(?:项|条|例)通过)",
        intro + " " + sections)
    durable = re.search(
        r"设计|架构|职责|验收标准|前置条件|执行步骤|测试步骤|测试用例|操作步骤|预期|流程|接口定义|"
        r"离线编译|配置恢复|安装步骤|prerequisites|test steps|expected|criteria", sections)
    return bool(result and not durable)


def acceptance(sections, identity):
    """泛称验收或测试的文档需同时有可复用的步骤和判定方法。"""
    if re.search(r"20\d\d ?[01]\d ?[0-3]\d", identity):
        return ""
    procedure = re.search(r"准备|步骤|操作流程|执行顺序|运行方法|本机运行|前置条件|测试环境|"
                          r"prerequisites|procedure|test steps", sections)
    criteria = re.search(r"预期|判定|通过条件|验收条件|通过标准|验收标准|判据|读数|expected|criteria", sections)
    if procedure and (criteria or PLAN.search(sections)):
        return ACCEPTANCE
    return ""


def research_document(name, title):
    """按篇名识别研究，避免把市场分析软件的手册、设计和验收方案当作市场研究。"""
    other_kinds = (SPEC, OPS, USAGE, PLAN, API, CLI, WHITEPAPER, REQ)
    for text in (words(title), words(PurePosixPath(name).stem)):
        match = RESEARCH.search(text)
        if match:
            tail = text[match.end():].lstrip()
            # 联合题名交给交付检查判断是否把不同读者的资料写在了一起。
            if re.match(r"(?:报告)?[与及和+]|(?:report )?and\b", tail):
                return True
            return not any(p.search(tail) for p in other_kinds)
        if any(p.search(text) for p in other_kinds):
            return False
    return False


def classify(name, title, body=b"", override=None, *, include_research=False):
    """按文档本身的用途分类。拒绝单次结果和过程资料，无法确认用途时返回空串。"""
    path = PurePosixPath(name)
    if excluded(name) or excluded(title):
        return ""
    stem, heading = words(path.stem), words(title)
    identity = stem + " " + heading
    dirs = {words(part) for part in path.parent.parts}
    if (dirs & {"proposals", "reports", "results", "test results", "test reports", "logs", "提案", "测试结果"}
            or PROCESS.search(identity) or any(PROCESS.fullmatch(part) for part in dirs)
            or re.search(r"提案|整改方案|差距分析|工作计划|任务清单|历史资料|同步完成|"
                         r"\b(?:gap analysis|remediation plan|project sync|worklog)\b", identity)):
        return ""

    sections, intro = outline(body)
    if research_document(name, title):
        # 只豁免正式英文篇名中的 report，保留对执行结果、过程笔记和工作目录的过滤。
        label = MARKET_REPORT.sub("", heading)
        filename = "" if stem == "report" else MARKET_REPORT.sub("", stem)
        if (not include_research or RESEARCH_NOTES.search(identity) or any(RESEARCH_NOTES.fullmatch(p) for p in dirs)
                or RESULT.search(label + " " + filename) or result_summary(intro, sections)):
            return ""
        return REQUIREMENTS
    if "调研" in identity:
        return ""
    # 正式验收报告须同时写出依据、覆盖范围和结论，单独的通过数或截图不能代替它。
    if re.search(r"验收报告|acceptance report", identity):
        formal = all(re.search(p, sections) for p in ("范围|scope", "标准|依据|准则|criteria", "结论|签收|decision"))
        return ACCEPTANCE if formal else ""
    if stem in {"readme", "index"} and heading.endswith(("模块", "目录", "模块文档", "索引", "导航")):
        return ""
    if RESULT.search(identity):
        return ""
    # 不能因一个历史数据小节丢掉整份设计或测试计划。仅在没有规范性章节时排除执行摘要。
    if result_summary(intro, sections):
        return ""
    if WHITEPAPER.search(identity):
        return REQUIREMENTS
    if re.search(r"需求与设计|需求及设计", heading):
        return DESIGN
    if REQ.search(identity) or dirs & {"requirements", "requirement", "需求", "需求文档"}:
        return REQUIREMENTS
    if PLAN.search(identity):
        return ACCEPTANCE
    if TEST.search(identity):
        return acceptance(sections, identity)
    # 明确的模块设计优先于它讨论的技术名词，命令和接口参考优先于父目录名。
    if re.search(r"概要设计|详细设计|模块设计|架构设计|module design", heading):
        return DESIGN
    if dirs & {"design", "designs", "architecture", "设计", "开发设计"} and SPEC.search(heading):
        return DESIGN
    if CLI.search(identity):
        return OPERATIONS
    if API.search(identity):
        return INTEGRATION
    if dirs & {"test", "tests", "testing", "acceptance", "测试", "验收"}:
        return acceptance(sections, identity)
    if "cli" in dirs:
        return OPERATIONS
    if dirs & {"api", "apis", "protocols", "integration", "sdk", "接口", "协议"}:
        return INTEGRATION
    if override:
        return canonical(override)
    if SPEC.search(identity) or dirs & {"design", "designs", "architecture", "设计", "开发设计"}:
        return DESIGN
    if USAGE.search(identity) or OPS.search(identity) or dirs & {"deploy", "deployment", "ops", "operations", "install", "cli", "部署", "运维"}:
        return OPERATIONS
    # 有些软件直接用项目首页提供独立的入门手册。纯跳转目录仍由上面的过滤规则排除。
    if stem in {"readme", "index"} and USAGE.search(sections):
        return OPERATIONS
    if re.search(r"性能与容量", heading) and re.search(r"比较吞吐|测试方法|基准环境", intro + " " + sections):
        return ACCEPTANCE
    if stem.endswith(" guide") or re.search(r"文件关联|读取位置|构建和安装|build and installation", sections):
        return OPERATIONS
    if "releases" in dirs and re.search(r"配置|迁移|安装|回退", sections):
        return OPERATIONS
    if dirs & {"modules", "module", "模块", "模块设计", "decisions"}:
        if stem == "readme":
            return ""
        if re.search(r"定位.{1,8}先查", intro):
            return OPERATIONS
        # 模块目录也常混有工作笔记和运行结果。由正文结构确认职责、流程和边界。
        if re.search(r"设计|架构|职责|生命周期|处理流程|实现原理|数据结构", heading + " " + sections):
            return DESIGN
        if re.search(r"操作步骤|操作示例|排查顺序|配置入口|启停|使用方式|使用方法|如何配置|配置与维护|配置任务|运行维护|升级步骤|读回和故障", sections):
            return OPERATIONS
        if re.search(r"接口与权限|对接说明|消息字段|协议格式|报文格式", sections):
            return INTEGRATION
        structure = re.findall(r"边界|算法|输入|输出|处理|流程|状态|失败|限制|资源|线程|接口|配置|恢复|回收|队列|事务|"
                               r"执行顺序|存储|数据流|并发|发布|报文|重组|匹配|方向|生效|入口|时序|协议|结构|关闭|查询|实现|告警|切换",
                               sections)
        if len(set(structure)) >= 2:
            return DESIGN
    return ""


def design_kind(info):
    """明确写出概要或详细设计时按标题分组，其他成对设计按模块归档。"""
    path = PurePosixPath(info["source"])
    text = words(path.stem + " " + info["title"])
    if re.search(r"详细设计|detailed design|\blld\b", text):
        return "详细设计"
    if re.search(r"概要设计|总体设计|high level design|\bhld\b", text):
        return "概要设计"
    if "modules" in path.parts or "module" in info or re.search(r"模块设计|module design", text):
        return "模块设计"
    if re.search(r"概要|总体|架构|architecture|overview|\bhld\b", text):
        return "概要设计"
    return "详细设计"
