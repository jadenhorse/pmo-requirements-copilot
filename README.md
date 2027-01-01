# PMO 业务需求辅助助手 / PMO Business Requirements Copilot

让产品经理先找到证据，再写需求。面向 PM/PMO 的本地、只读需求工作台：从需求录入到 PRD 草案、界面设计建议和验收测试计划，将每条需求连接到可核对的业务资料和未决问题。

Evidence-first requirements copilot for product managers. Turns an intake into a traceable PRD draft, UX recommendations and acceptance scenarios, using local Wiki and authorized collaboration exports.

> **MVP / 演示边界**：纯 Python、离线词项检索和可解释工作流，不调用大模型；飞书、钉钉默认采用本地归一化导出适配器与合成样例，另有授权只读导入实现及模拟测试，尚未完成真实线上 API 验证。所有产出均需人工确认；不自动审批或修改知识库；默认核心不外发。可选企业聊天机器人仅对授权的当前消息回复。

## 快速体验 / Quick start

Python 3.10+，无第三方依赖，不需要 API Key。进入本仓库根目录：

    python -m pm_agent --feishu demo/exports/feishu.json --dingtalk demo/exports/dingtalk.json serve

浏览器打开 http://127.0.0.1:8769 ，默认带入合成采购审批需求。录入需求方、角色、结果、当前 UI 和约束，查看生成的 PRD、UI 建议、验收用例和证据引用。也支持 JSON 导出。

CLI / 无界面：

    python -m pm_agent --feishu demo/exports/feishu.json --dingtalk demo/exports/dingtalk.json prd "采购审批列表需要状态筛选及超时提醒" --actors "采购申请人、部门审批人" --outcome "减少人工催办"
    python -m pm_agent ask "审批数据权限如何定义"
    python -m pm_agent onboard --focus "采购审批业务"
    python -m unittest discover -s tests -v

## Workflows / 工作流

| Workflow | Output |
|--|--|
| PRD draft | Structured intake, missing fields, scoped proposed requirements P01…, evidence references and owner gate |
| UI recommendations | Draft design decisions with requirement traceability; list filters/reminders have scenario-specific proposals |
| Acceptance | Given/When/Then cases linked to requirements and UI proposals; thresholds are not fabricated |
| Wiki Q&A | Original passages, source, line range, version and SHA-256, or explicit insufficient-evidence state |
| Onboarding | A 10-day suggested learning map with supporting documents |
| Sources | Local Markdown and normalized read-only Feishu/DingTalk exports |

## Architecture

    Authorized local sources
        -> Wiki / collaboration-export adapters
        -> workspace-bound document index
        -> CJK bigram + English token IDF retrieval
        -> requirement review / scenario playbooks
        -> linked PRD + UI + acceptance + source evidence
        -> human sign-off (external to system)

- Every source excerpt links back to exact lines and a content hash; hash is for reproducibility and does not authenticate provenance.
- No model-generated claims or remote calls in the default workflow; no write-back or implied approval; optional chat adapters reply only to explicitly allowlisted incoming messages. Source text is treated as data; a basic warning filters obvious instructions, not a comprehensive security classifier.
- Each process loads one workspace; mismatched export/document workspace and duplicate source IDs are rejected. This is not multi-tenant production authentication or per-record ACL enforcement.
- Browser server is local loopback only. No external scripts, no access logs, cross-origin requests refused. Do not expose via public tunnels.
- Real enterprise connector verification, ACL validation and change synchronization remain future work. Optional model callable and authorized import adapters are implemented but not provider-live-tested.

## Demo artifacts
- demo/sample_prd.json — reproducible structured output using the fictional CloudHarbor company.
- demo/sample_prd.md — human-readable example of the same output.
- docs/CONNECTORS.md — read-only connector boundary and proposed live integration acceptance criteria.
- tests/test_agent.py — test suite (scope isolation, exact citations, abstention, deterministic output, HTTP, security negatives).

## Portfolio wording
"独立个人作品：开发 PMO 业务需求辅助助手 MVP，设计本地 Wiki/协作资料只读适配器、可追溯检索、结构化 PRD 与 UI 建议及 Given/When/Then 验收草案工作流；使用合成资料及自动化测试验证。"
Do not describe synthetic demos as enterprise production deployment or live integration.

## Optional model planner / 可选模型规划器

The default is deterministic offline. An application developer may explicitly inject a callable using Python:

    from pm_agent.__main__ import build
    from pm_agent.workflow import PMCopilot
    baseline = build("demo/wiki", "demo")
    # model_callable is supplied by your authorized application.
    # It takes a JSON-compatible request object and returns a JSON object or string.
    agent = PMCopilot(baseline.index, planner=model_callable)
    draft = agent.prd("采购审批状态筛选")

No model SDK, transport, API credential or real-model invocation is shipped/tested. The caller is responsible for any outbound data permission, privacy controls and cost. The callable receives a bounded intake, selected evidence snippets and explicit output schema. Unrecognized evidence IDs, non-exact citation quotes, extraneous fact/action fields, broken requirement links, missing coverage and exceptions trigger transparent offline fallback. No semantic entailment is certified: even structurally validated model proposals are unapproved drafts requiring human verification. Tests use injected synthetic fixtures, not real inference.

Static demonstration: open demo/preview.html directly (no Python needed). It illustrates the same actual offline-generated synthetic report, not a live web application.

## v0.2 — Product operations toolbox / 产品实战工具箱

In the local browser, select 产品运营工具箱, choose a synthetic scenario, inspect or edit the structured inputs and run the calculation. No real user counts or performance targets are fabricated.

| Tool | Practical output |
|--|--|
| RICE | Compare explicit reach, impact (0.25–3), confidence (0–100%), effort with common period/units and documented basis. Missing/invalid inputs remain unranked; ties preserved. |
| Instrumentation | Event triggers, source, identity/dedupe, typed classified properties; metric numerator/denominator, population, time window, validation, guardrail, owner and targets. Missing or invalid dependencies become gaps. Declared confirmation is not an independently verified sign-off. |
| Change impact | Diff same-workspace requirement versions at field level. Propagate previous/new dependency links to UI and Given/When/Then cases, flag removed cases and uncovered requirements. No automatic test execution or semantic equivalence claim. |
| Decision log | Record proposed / declared-decided / superseded decisions. Flag exact topic/value conflicts and incomplete decision ownership. Not an arbitrary-language contradiction classifier. |

CLI:

    python -m pm_agent ops demo/ops_rice.json
    python -m pm_agent ops demo/ops_metrics.json
    python -m pm_agent ops demo/ops_impact.json
    python -m pm_agent ops demo/ops_decisions.json

Synthetic case: status filters score 210, timeout reminders score 90; automated approval remains unscored due to missing assumptions. Metric target is deliberately unset. Changes to P01/P06 impact UI01/UI05 and regression cases AT01, AT03, AT07, AT08. A separate decision log flags a disagreement about calendar-time vs working-time reminders.

### Optional authorized connector imports (not live-verified)

The core remains offline by default. Optional read-only Feishu and DingTalk import adapter code is provided and tested with mock contracts, not real enterprise credentials or API calls. Only authorized/allowlisted documents should be fetched; see docs/LIVE_IMPORT.md for the configuration and security boundaries. Do not claim actual enterprise integration until real permissions and end-to-end provider tests pass.

## v0.3 — Enterprise bot gateways / 飞书与钉钉开放平台机器人

Optional enterprise self-built app bots: Feishu persistent connection and DingTalk Stream, conversation-specific replies with explicit tenant/chat/sender allowlist and durable deduplication. Use `/ask`, `/review`, `/prd`, `/ui`, `/accept` and `/ops` in a test chat. No public inbound webhook or paid model needed by the default core. Provision credentials separately; actual tenant deployment is not yet tested. See [enterprise bot setup](docs/BOTS.md) and synthetic [route configuration](demo/bot_routes.example.json).
