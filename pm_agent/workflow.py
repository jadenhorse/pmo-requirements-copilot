"""Bounded, inspectable retrieval workflows with human-owned decisions.
No network, no language model, no mutation, no hidden chain-of-thought.
"""
import re
from .index import tokenize

# Detect obvious instruction-like text in source passages. This is only a warning,
# not a comprehensive adversarial classifier. Offline flow never executes text.
INSTRUCTION = re.compile(r"ignore (all |previous )?instructions|忽略.{0,12}(指令|要求)|system prompt|上传.{0,10}(密码|密钥)|delete all", re.I)


def _safe_evidence(results):
    usable, omitted = [], []
    for row in results:
        if INSTRUCTION.search(row["excerpt"]):
            omitted.append(row["source_id"])
        else:
            usable.append({**row, "id": f"E{len(usable) + 1}"})
    return usable, omitted


class PMCopilot:
    def __init__(self, index, planner=None):
        self.index = index
        self.planner = planner

    def _retrieve(self, q, top_k):
        return _safe_evidence(self.index.search(q, top_k))

    def ask(self, question):
        matches, omitted = self._retrieve(question, 6)
        # Avoid claiming incidental one-term overlap is adequate.
        q = set(tokenize(question))
        support = [e for e in matches if len(q.intersection(tokenize(e["excerpt"]))) >= min(2, len(q))]
        return {"workflow": "wiki_qa", "workspace": self.index.workspace,
                "status": "EVIDENCE_FOUND" if support else "INSUFFICIENT_EVIDENCE",
                "question": question,
                "answer": ("以下是可追溯的相关资料摘录。它们不是模型生成的事实结论，"
                           "请核对版本与上下文。" if support else
                           "没有足够资料回答。请补充业务名词、系统名称或现行文档。"),
                "evidence": support, "omitted_sources": omitted,
                "actions": [{"tool": "wiki.search", "result_count": len(matches)}]}

    def onboard(self, focus="业务 产品 指标 流程 负责人 需求 数据 发布"):
        if not isinstance(focus, str) or len(focus) > 3500:
            raise ValueError("focus must be text, up to 3500 characters")
        topics = [
            ("第1–2天 / Map the business", "明确业务目标、客户、价值链、关键指标",
             "业务 产品 客户 指标 目标 收入 转化"),
            ("第3–4天 / Map the workflow", "走通用户、运营、研发工作流；画端到端流程图",
             "工作流 角色 需求 提审 发布 交付"),
            ("第5–7天 / Understand data", "核对指标口径、数据来源、质量与权限",
             "指标 数据 口径 权限 风险 日志"),
            ("第8–10天 / Review & deliver", "选一件小需求，与负责人确认验收和回滚方案",
             "需求 评审 验收 发布 回滚 负责人 风险"),
        ]
        combined, seen, warnings, tasks = [], {}, set(), []
        for title, objective, query in topics:
            rows, omitted = self._retrieve(focus + " " + query, 5)
            warnings.update(omitted)
            ids = []
            for r in rows[:3]:
                key = (r["source_id"], r["start_line"], r["end_line"])
                if key not in seen:
                    seen[key] = f"E{len(combined)+1}"
                    combined.append({**r, "id": seen[key]})
                ids.append(seen[key])
            tasks.append({"phase": title, "objective": objective, "evidence_ids": ids,
                          "next_step": "向实际负责人核对是否仍有效" if ids else "向主管索取相关现行文档"})
        return {"workflow": "onboarding", "workspace": self.index.workspace,
                "status": "PLAN_WITH_EVIDENCE" if combined else "NEEDS_DOCUMENTS",
                "plan": tasks, "evidence": combined, "omitted_sources": sorted(warnings),
                "actions": [{"tool": "wiki.search", "calls": 4}],
                "note": "这是建议性学习计划，并非公司正式培训安排。"}

    def review(self, demand):
        if not isinstance(demand, str) or not 1 <= len(demand.strip()) <= 4000:
            raise ValueError("demand must be 1-4000 characters")
        # Different checks for each review dimension, with a bounded retrieval depth.
        dimensions = [
            ("业务目标 / Outcome", "业务 目标 客户 指标 转化", "需求解决谁的什么问题？基线与目标是什么？"),
            ("流程与角色 / Workflow", "流程 角色 负责人 权限 操作", "当前流程如何运行？谁使用、谁负责？"),
            ("数据与风险 / Data & risk", "指标 数据 口径 权限 风险 日志", "数据来源、口径、权限与异常处理如何定义？"),
            ("验收与发布 / Acceptance", "需求 评审 验收 发布 回滚", "验收标准、灰度、回滚及未决依赖是什么？"),
        ]
        combined, seen, warnings, checks = [], {}, set(), []
        demand_tokens = set(tokenize(demand))
        for label, terms, question in dimensions:
            rows, omitted = self._retrieve((demand + " " + terms)[:4000], 8)
            warnings.update(omitted)
            # An evidence row must have some demand-specific overlap to be
            # considered a related lead; otherwise only generic questions.
            related = [r for r in rows if demand_tokens.intersection(tokenize(r["excerpt"]))]
            ids = []
            for r in related[:2]:
                k = (r["source_id"], r["start_line"], r["end_line"])
                if k not in seen:
                    seen[k] = f"E{len(combined)+1}"
                    combined.append({**r, "id": seen[k]})
                ids.append(seen[k])
            checks.append({"dimension": label,
                           "question": question,
                           "suggestion": "检查附带资料的适用范围并请负责人确认；不能仅凭检索结果定方案。"
                           if ids else "缺少直接相关证据，向需求方索取资料，不推断业务规则。",
                           "evidence_ids": ids, "status": "RELATED_EVIDENCE" if ids else "MISSING_EVIDENCE"})
        return {"workflow": "requirements_review", "workspace": self.index.workspace,
                "status": "HUMAN_REVIEW_REQUIRED", "demand": demand, "checks": checks,
                "evidence": combined, "omitted_sources": sorted(warnings),
                "next_steps": ["整理目标、范围、不做项和未决问题", "与需求方确认指标口径及验收标准",
                               "由产品负责人决定排期；本工具不自动审批或承诺交付"],
                "actions": [{"tool": "wiki.search", "calls": 4}]}

    def prd(self, demand, *, requester="", actors="", outcome="", current_ui="", constraints=""):
        """Produce a traceable *draft*, separating supplied facts from proposals."""
        if not isinstance(demand, str) or not demand.strip():
            raise ValueError("demand must not be empty")
        if any(not isinstance(v, str) or len(v) > 4000 for v in (requester, actors, outcome, current_ui, constraints)):
            raise ValueError("intake fields must be text no longer than 4000 characters")
        intake = {"demand": demand, "requester": requester, "actors": actors,
                  "outcome": outcome, "current_ui": current_ui, "constraints": constraints}
        combined_demand = " ".join(v for v in intake.values() if v)
        # Avoid silently truncating context; require the submitter to narrow scope.
        if len(combined_demand) > 4000:
            raise ValueError("total intake must be <=4000 characters")
        base = self.review(combined_demand)
        # Explicitly label every suggested requirement as pending human agreement.
        sections = [
            ("P01", "业务目标与范围", "明确需求方、使用角色、当前痛点、指标基线及期望结果", 0),
            ("P02", "流程与权限", "梳理现状到目标流程；定义状态、权限、异常和跨角色协同", 1),
            ("P03", "数据口径", "确认指标定义、数据来源、更新频率和隐私权限", 2),
            ("P04", "验收、发布与回滚", "确认验收标准，覆盖主流程和异常，制定灰度及回滚计划", 3),
        ]
        requirements = [{
            "id": rid, "title": title, "proposal": text, "status": "PROPOSED",
            "evidence_ids": base["checks"][i]["evidence_ids"],
            "open_question": base["checks"][i]["question"]
        } for rid, title, text, i in sections]
        ui = [
            {"id": "UI01", "proposal": "主页面明确主体、核心操作和当前状态；重要操作提供确认反馈。",
             "rationale": "降低误操作；先与使用人验证操作优先级。",
             "depends_on": ["P01", "P02"]},
            {"id": "UI02", "proposal": "空态、加载、失败、无权限和异常状态各提供明确反馈；不展示不必要的敏感字段。",
             "rationale": "提升可恢复性及数据安全；结合实际数据和权限设计。",
             "depends_on": ["P02", "P03"]},
            {"id": "UI03", "proposal": "使用可键盘操作、清晰标签、移动端可读布局，避免仅靠颜色表达状态。",
             "rationale": "覆盖可访问性与移动场景，具体页面结构待用户测试。",
             "depends_on": ["P02","P04"]}
        ]
        test_plan = [
            {"id": "AT01", "covers": ["P01", "P02"], "given": "角色权限允许且测试数据齐全",
             "when": "用户执行需求主流程", "then": "实现需求方确认的目标并看到明确状态反馈；目标待签核"},
            {"id": "AT02", "covers": ["P02", "P03", "UI02"], "given": "用户无权限或数据缺失",
             "when": "用户尝试执行流程", "then": "操作被明确拒绝或要求补充，不泄露禁止访问的资料"},
            {"id": "AT03", "covers": ["P02", "UI01", "UI02"], "given": "请求失败或操作重复提交",
             "when": "用户重试", "then": "显示可恢复错误；不产生重复业务记录"},
            {"id": "AT04", "covers": ["P03", "P04"], "given": "测试数据和指标口径已由业务负责人签核",
             "when": "运行验收对账", "then": "实际结果与预期口径一致；阈值需明确"},
            {"id": "AT05", "covers": ["P04", "UI03"], "given": "桌面、移动端和灰度环境准备完成",
             "when": "执行键盘操作、缩放和回滚演练", "then": "状态可读可操作，失败时能按确认方案恢复"},
        ]
        def refs(term):
            rows, omitted = self._retrieve(term, 8)
            base["omitted_sources"] = sorted(set(base["omitted_sources"]) | set(omitted))
            evidence = base["evidence"]
            known = {(e["source_id"], e["start_line"], e["end_line"]): e["id"] for e in evidence}
            for row in rows:
                if term not in row["excerpt"]:
                    continue
                key = (row["source_id"], row["start_line"], row["end_line"])
                if key not in known:
                    known[key] = f"E{len(evidence)+1}"
                    evidence.append({**row, "id": known[key]})
            base["actions"].append({"tool": "wiki.search", "query": term, "result_count": len(rows)})
            return [e["id"] for e in evidence if term in e["excerpt"]]
        if "筛选" in demand or "筛查" in demand:
            requirements.append({"id":"P05","title":"列表筛选",
                "proposal":"定义允许筛选的状态、时间范围、重置规则与服务端分页；结果始终受角色权限约束。",
                "status":"PROPOSED","evidence_ids":refs("筛选"),
                "open_question":"默认筛选条件、可选状态及筛选结果条数如何验收？"})
            ui.append({"id":"UI04","proposal":"将高频状态筛选、清空条件和结果条数放在列表上方；零结果提供清除筛选入口。",
                       "rationale":"减少无效搜索；字段与默认值由使用者验证。","depends_on":["P05"]})
            test_plan.append({"id":"AT06","covers":["P05","UI04"],
                "given":"测试账号有权查看 A、B 两种状态数据，无权查看其他部门记录",
                "when":"选择 A 状态并翻页，再清空筛选",
                "then":"只返回有权限的 A 状态数据，条数与查询结果一致；清空后恢复可见全集。"})
        if "提醒" in demand or "通知" in demand:
            requirements.append({"id":"P06","title":"通知及提醒",
                "proposal":"定义触发时间、时间口径、当前责任人、免打扰及去重规则；保留失败日志和重试状态。",
                "status":"PROPOSED","evidence_ids":refs("提醒"),
                "open_question":"触发阈值、工作时段、渠道、升级和撤销规则尚需确认。"})
            ui.append({"id":"UI05","proposal":"列表显示等待时间及提醒状态；在详情中显示发送记录和失败原因。",
                       "rationale":"方便确认是否已经催办并避免重复打扰。","depends_on":["P06"]})
            test_plan.extend([
                {"id":"AT07","covers":["P06","UI05"],
                 "given":"待办已超过业务确认的超时阈值，责任人有效且处于允许提醒时段",
                 "when":"调度任务触发后再次执行同一任务",
                 "then":"仅向确认的责任人发送一次提醒，记录发送结果及业务键。"},
                {"id":"AT08","covers":["P06","UI05"],
                 "given":"待办已完成或处于确认的免打扰时段",
                 "when":"提醒任务执行",
                 "then":"不发送不适用提醒；记录抑制原因，不向无权限人员暴露待办。"}])
        gaps = [k for k in ("requester", "actors", "outcome", "current_ui", "constraints") if not intake[k].strip()]
        draft = {**base, "workflow": "pmo_prd", "intake": intake,
                "draft_title": "需求评审 / PRD（待确认）",
                "requirements": requirements, "ui_recommendations": ui,
                "acceptance_tests": test_plan, "missing_intake_fields": gaps,
                "scope": {"in_scope": [demand], "out_of_scope": ["未获需求方确认的新增功能", "未批准的数据访问或外部发布"]},
                "owner_gate": "以上均为待验证建议，须由业务与产品负责人确认，不可直接作为开发承诺。"}
        from .planner import apply_planner
        return apply_planner(draft, self.planner)
