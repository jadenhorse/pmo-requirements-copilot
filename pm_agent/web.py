"""Read-only local Web UI; binds loopback only; no third-party scripts."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


PAGE = r'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PMO 业务需求辅助助手</title>
<style>
:root{color-scheme:light;font-family:Inter,system-ui,-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;background:#f7f8fc;color:#18243d}
*{box-sizing:border-box}body{margin:0}header{background:#152b49;color:white;padding:24px max(24px,calc((100% - 1240px)/2));display:flex;justify-content:space-between;gap:18px;align-items:center}
header h1{font-size:21px;line-height:1.35;margin:0;font-weight:700}header p{margin:5px 0 0;color:#b4c7dd;font-size:14px}
.badge{color:#c7e9dc;border:1px solid #588074;padding:7px 10px;font-size:12px;border-radius:5px;white-space:nowrap}
main{max-width:1280px;margin:auto;padding:24px;display:grid;grid-template-columns:370px 1fr;gap:24px}
section,aside{border:1px solid #dce3eb;background:white;border-radius:12px;padding:22px;box-shadow:0 6px 24px #1b2b4610;align-self:start}
h2{font-size:18px;margin:0 0 14px}h3{font-size:16px;margin:22px 0 9px}p{line-height:1.65!important}small{color:#637187;font-size:12px}
label{display:block;font-weight:600;font-size:13px;margin:14px 0 7px}
input,textarea,select{font:inherit;width:100%;padding:10px;border-radius:6px;border:1px solid #cbd5e1;background:white;color:#18243d}
textarea{min-height:94px;resize:vertical}textarea:focus,input:focus,select:focus{outline:2px solid #5b8bff}
button{font:inherit;cursor:pointer;border:0;border-radius:7px;padding:11px 15px;color:white;background:#315fb4;font-weight:600}
button.secondary{background:#eaf0fb;color:#214f96}button:disabled{opacity:.5;cursor:not-allowed}.actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:16px}
.note{padding:13px;margin:12px 0;background:#fff9e8;border:1px solid #e6d6ac;border-radius:7px;font-size:13px;line-height:1.6}.tag{display:inline-flex;margin:3px 4px 3px 0;padding:3px 7px;border-radius:4px;background:#e9eff8;color:#2c527e;font-size:12px}
.card{padding:14px;margin:9px 0;background:#f8fafc;border:1px solid #dfe6ee;border-radius:7px;overflow-wrap:anywhere}
.card p{margin:7px 0;font-size:14px}.evidence pre{white-space:pre-wrap;font:inherit;font-size:13px;background:white;padding:10px;border:1px solid #dbe4ef;line-height:1.5}.evidence small{overflow-wrap:anywhere;display:block}
.status{font-size:13px;font-weight:600;color:#365d84}.muted{color:#637187;font-size:14px}.error{color:#a52a35;font-weight:600}
@media(max-width:800px){main{display:block;padding:14px}aside{margin-bottom:18px}header{padding:16px;align-items:start;flex-wrap:wrap}section,aside{padding:16px}}
</style>
</head>
<body>
<header><div><h1>PMO 业务需求辅助助手</h1><p>Business Requirements Copilot · Evidence-first workspace</p></div><span class="badge">本地 · 只读 · 合成样例</span></header>
<main>
<aside><h2>需求录入</h2><p class="muted">从 Wiki 和已授权的本地协作资料提取证据，形成可复核的 PRD 草案。不会修改源系统或自动审批。</p>
<label for="mode">工作模式</label><select id="mode"><option value="prd">PRD 与验收草案</option><option value="ask">知识检索</option><option value="onboard">入职业务地图</option><option value="ops">产品运营工具箱</option></select>
<div id="demandArea"><label for="demand">需求描述 / 业务问题</label><textarea id="demand" maxlength="1600">采购审批列表需要增加待办状态筛选和超时提醒，减少人工催办。</textarea></div>
<div id="fields">
<label for="requester">需求方</label><input id="requester" value="虚构运营负责人" maxlength="300">
<label for="actors">涉及角色</label><input id="actors" value="采购申请人、部门审批人" maxlength="300">
<label for="outcome">预期结果</label><input id="outcome" value="缩短待办搜索和审批时长" maxlength="400">
<label for="current_ui">当前界面</label><input id="current_ui" value="审批列表支持状态与提交时间筛选" maxlength="400">
<label for="constraints">约束 / 风险</label><input id="constraints" placeholder="例如：权限、数据口径、依赖" maxlength="400">
</div>
<div id="opsFields" hidden>
<label for="opsExample">选择工具与示例（虚构数据）</label>
<select id="opsExample"><option value="rice">RICE 优先级</option><option value="metrics">埋点与指标验收</option><option value="impact">版本影响与回归</option><option value="decisions">决策冲突</option></select>
<label for="opsJson">输入 JSON（可编辑，数值与口径须由使用者提供）</label>
<textarea id="opsJson" style="min-height:270px"></textarea>
<button class="secondary" type="button" id="loadExample" style="margin-top:8px">加载合成示例</button>
</div>
<div class="actions"><button id="run">生成需求草案</button><button class="secondary" id="save" disabled>导出报告 JSON</button></div>
<h3>资料范围</h3><div id="sources" class="muted">读取中…</div></aside>
<section><h2>需求工作台</h2><div id="result" aria-live="polite"><p class="muted">在左侧录入需求，生成带证据的需求、UI 建议和验收用例。</p></div></section>
</main>
<script>
const $=id=>document.getElementById(id), result=$('result');
let last=null;
const opsExamples=__OPS_EXAMPLES__;
function el(tag, text, cls){const x=document.createElement(tag); if(text!==undefined)x.textContent=text; if(cls)x.className=cls; return x;}
function add(parent,tag,text,cls){const x=el(tag,text,cls);parent.append(x);return x;}
function section(parent,title){add(parent,'h3',title);}
function card(parent,title,lines,refs=[]){let c=add(parent,'div',undefined,'card');add(c,'strong',title);for(const l of lines)add(c,'p',l);for(const r of refs)add(c,'span',r,'tag');return c;}
function render(data){
 result.replaceChildren();last=data;$('save').disabled=false;
 add(result,'div',data.status,'status');
 if(data.owner_gate)add(result,'div',data.owner_gate,'note');
 if(data.planner)add(result,'p','生成方式：'+data.planner.mode+' · '+data.planner.reason,'muted');
 if(data.note)add(result,'p',data.note,'note');
 if(data.answer)add(result,'p',data.answer);
 if(data.missing_intake_fields?.length)add(result,'p','待补充：'+data.missing_intake_fields.join('、'),'note');
 if(data.requirements){section(result,'PRD 草案 · 建议事项');for(const r of data.requirements)card(result,r.id+' · '+r.title,[r.proposal,'待确认：'+r.open_question],r.evidence_ids);}
 if(data.ui_recommendations){section(result,'UI 优化 · 待验证设计');for(const r of data.ui_recommendations)card(result,r.id,[r.proposal,r.rationale],r.depends_on);}
 if(data.acceptance_tests){section(result,'验收测试计划');for(const t of data.acceptance_tests)card(result,t.id,['Given · '+t.given,'When · '+t.when,'Then · '+t.then],t.covers);}
 if(data.plan){section(result,'建议学习路线');for(const t of data.plan)card(result,t.phase,[t.objective,t.next_step],t.evidence_ids);}
 if(data.checks && !data.requirements){section(result,'评审维度');for(const t of data.checks)card(result,t.dimension,[t.question,t.suggestion],t.evidence_ids);}
 if(data.ranked){section(result,'优先级计算');for(const r of data.ranked)card(result,r.rank+' · '+r.title,[r.formula+' = '+r.score,...Object.entries(r.basis).map(([k,v])=>k+'：'+v)]);section(result,'未评分需求');for(const r of data.unscored)card(result,r.title,[r.reason||'缺失：'+r.missing.join('、')]);}
 if(data.events){section(result,'埋点契约');for(const r of data.events)card(result,r.event,['触发：'+r.trigger,'来源：'+r.source,'去重：'+r.dedupe_key,...(r.properties||[]).map(p=>p.name+' / '+p.type+' / '+p.classification)]);section(result,'指标验收');for(const r of data.metrics)card(result,r.id+' · '+r.name,[r.status,'分子：'+r.numerator,'分母：'+r.denominator,'窗口：'+r.window,'来源：'+r.source,'目标：'+(r.target??'待确认'),'护栏：'+r.guardrail,'校验：'+r.validation]);section(result,'缺口与检查');for(const q of [...(data.gaps||[]),...(data.acceptance_checks||[])])add(result,'p','• '+q);}
 if(data.changes){section(result,'版本差异');for(const [group,r] of Object.entries(data.changes))card(result,group,['新增：'+r.added.join('、'),'删除：'+r.removed.join('、'),'修改：'+r.modified.map(x=>x.id+' ('+x.fields.join(',')+')').join('、')]);section(result,'回归影响');card(result,'需求 / UI',['需求：'+data.impacted_requirements.join('、'),'UI：'+data.impacted_ui.join('、'),'欠缺直接验收：'+data.requirements_without_direct_acceptance.join('、')]);for(const r of data.regression_cases)card(result,r.id,[r.status]);}
 if(data.conflicts){section(result,'冲突与待定决策');for(const r of data.conflicts)card(result,r.topic,r.values,r.ids);for(const r of data.unresolved)card(result,r.id,[r.reason]);}
 if(data.next_steps){section(result,'后续动作');for(const s of data.next_steps)add(result,'p','• '+s);}
 if(data.evidence!==undefined){
 section(result,'证据与引用（原文资料）');
 if(!data.evidence?.length)add(result,'p','未找到相关证据。请补充资料。','muted');
 for(const e of data.evidence||[]){
   let c=add(result,'div',undefined,'card evidence');add(c,'strong',e.id+' · '+e.title);
   add(c,'small',e.locator+' · '+e.version+' · L'+e.start_line+'–'+e.end_line);
   add(c,'pre',e.excerpt);add(c,'small','SHA-256 '+e.sha256);
 }
 if(data.omitted_sources?.length)add(result,'p','已排除含疑似越权指令的资料段落：'+data.omitted_sources.join('、'),'note');
 }
}
function loadExample(){const k=$('opsExample').value;$('opsJson').value=JSON.stringify(opsExamples[k],null,2);}
$('loadExample').onclick=loadExample;$('opsExample').onchange=loadExample;
$('mode').addEventListener('change',()=>{const m=$('mode').value;$('fields').hidden=m!=='prd';$('demandArea').hidden=m==='ops';$('opsFields').hidden=m!=='ops';if(m==='ops'&&!$('opsJson').value)loadExample();$('run').textContent={prd:'生成需求草案',ask:'检索证据',onboard:'生成学习路线',ops:'运行产品工具'}[m];});
$('run').onclick=async()=>{const b=$('run');b.disabled=true;result.replaceChildren(el('p','检索知识资料并生成中…','muted'));try{
 let body={mode:$('mode').value,demand:$('demand').value};for(const key of ['requester','actors','outcome','current_ui','constraints'])body[key]=$(key).value;
 if(body.mode==='ops')body={mode:'ops',payload:JSON.parse($('opsJson').value)};
 const res=await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const data=await res.json();if(!res.ok)throw Error(data.error||'请求失败');render(data);
 }catch(e){result.replaceChildren(el('p',e.message,'error'));last=null;$('save').disabled=true;}finally{b.disabled=false;}};
$('save').onclick=()=>{if(!last)return;let url=URL.createObjectURL(new Blob([JSON.stringify(last,null,2)],{type:'application/json'}));let a=document.createElement('a');a.href=url;a.download='pmo-prd-draft.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
fetch('/api/sources').then(r=>r.json()).then(xs=>{$('sources').replaceChildren();for(const d of xs)add($('sources'),'div',d.type+' · '+d.title);}).catch(()=>$('sources').textContent='资料读取失败。');
</script>
</body></html>'''


def make_handler(agent):
    from pathlib import Path
    demo_root=Path(__file__).resolve().parents[1]/"demo"
    examples={}
    for key in ("rice","metrics","impact","decisions"):
        path=demo_root/f"ops_{key}.json"
        if path.is_file():
            examples[key]=json.loads(path.read_text(encoding="utf-8"))
    # Examples are fixed bundled synthetic fixtures. Escape HTML delimiters
    # defensively when embedding JSON in script.
    page=PAGE.replace("__OPS_EXAMPLES__",json.dumps(examples,ensure_ascii=False).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026"))
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            # Requests may include confidential paths; no access-log output.
            return

        def reply(self, status, body, mime="application/json; charset=utf-8"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body, ensure_ascii=False).encode()
            elif isinstance(body, str):
                body = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def local_host(self):
            host = self.headers.get("Host", "")
            return host in {f"127.0.0.1:{self.server.server_port}",
                            f"localhost:{self.server.server_port}"}

        def do_GET(self):
            if not self.local_host():
                self.reply(403, {"error": "Loopback host required"})
                return
            if self.path == "/":
                self.reply(200, page, "text/html; charset=utf-8")
            elif self.path == "/api/sources":
                self.reply(200, [{"id": d.source_id, "type": d.source_type, "title": d.title}
                                 for d in agent.index.documents])
            else:
                self.reply(404, {"error": "Not found"})

        def do_POST(self):
            if not self.local_host():
                self.reply(403, {"error": "Loopback host required"})
                return
            if self.path != "/api/run":
                self.reply(404, {"error": "Not found"})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 64000 or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                    raise ValueError("Invalid request content")
                host = self.headers.get("Host", "")
                # Browser pages from other origins cannot issue useful requests.
                origin = self.headers.get("Origin")
                if origin is not None and origin != "http://" + host:
                    self.reply(403, {"error": "Cross-origin requests refused"})
                    return
                obj = json.loads(self.rfile.read(size))
                if not isinstance(obj, dict):
                    raise ValueError("Expected JSON object")
                mode, demand = obj.get("mode"), obj.get("demand")
                if mode == "prd":
                    out = agent.prd(demand, **{k: obj.get(k, "") for k in
                                            ("requester", "actors", "outcome", "current_ui", "constraints")})
                elif mode == "ask":
                    out = agent.ask(demand)
                elif mode == "onboard":
                    out = agent.onboard(demand)
                elif mode == "ops":
                    from .product_ops import run_product_ops
                    out = run_product_ops(obj.get("payload"))
                else:
                    raise ValueError("Unknown workflow")
                self.reply(200, out)
            except (ValueError, TypeError, AttributeError) as exc:
                self.reply(400, {"error": str(exc)})
    return Handler


def serve(agent, port):
    if not 1024 <= port <= 65535:
        raise ValueError("Port must be 1024-65535")
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(agent))
    print(f"PMO Copilot demo: http://127.0.0.1:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
