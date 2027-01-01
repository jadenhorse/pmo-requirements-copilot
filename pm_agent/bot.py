"""Enterprise-chat boundary. All decisions remain human-owned; no message history is collected."""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import json
import logging
from pathlib import Path
from queue import Queue, Full
import sqlite3
import threading

from .product_ops import run_product_ops

HELP = ('PMO 业务需求辅助助手（建议，非审批）\n'
        '/ask 业务问题 | /review 需求评审 | /prd 需求草案 | /ui UI建议 | /accept 验收方案\n'
        '/ops JSON：RICE、埋点、变更影响、决策冲突（参照仓库 demo 示例）\n'
        '默认消息按业务问答处理。输出需人工复核，不自动执行或修改企业数据。')

@dataclass(frozen=True)
class Incoming:
    platform: str
    tenant: str
    chat: str
    sender: str
    kind: str
    message_id: str
    text: str
    mentioned: bool = False

    @property
    def route(self):
        return self.platform, self.tenant, self.chat, self.sender, self.kind

    @property
    def key(self):
        return hashlib.sha256(json.dumps([self.platform, self.tenant, self.chat, self.message_id]).encode()).hexdigest()


def config(path):
    obj = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(obj,dict) or not isinstance(obj.get('allow'),list) or not obj['allow']:
        raise ValueError('explicit nonempty allowlist required')
    allowed = set()
    for item in obj['allow']:
        vals=tuple(item.get(k) for k in ('platform','tenant','chat','sender','kind')) if isinstance(item,dict) else ()
        if len(vals)!=5 or any(not isinstance(v,str) or not v.strip() or '*' in v or len(v)>256 for v in vals) or vals[0] not in ('feishu','dingtalk') or vals[4] not in ('direct','group'):
            raise ValueError('invalid allowlist route')
        allowed.add(vals)
    robot_id=obj.get('feishu_bot_open_id','')
    if any(r[0]=='feishu' and r[4]=='group' for r in allowed) and not robot_id:
        raise ValueError('Feishu group route needs robot open_id')
    return allowed,robot_id


def render(result):
    rows=['PMO 建议（待人工确认）', '状态：'+str(result.get('status',''))]
    if result.get('answer'): rows.append(result['answer'])
    for field,label,keys in [('checks','评审要点',('dimension','question','suggestion','evidence_ids')),
                             ('requirements','需求草案',('id','title','proposal','open_question','evidence_ids')),
                             ('ui_recommendations','UI建议',('id','proposal','depends_on')),
                             ('acceptance_tests','验收方案',('id','given','when','then','covers'))]:
        if result.get(field):
            rows.append(label+'：')
            for item in result[field]:
                rows.append(' | '.join(','.join(str(v) for v in item[k]) if isinstance(item.get(k),list) else str(item[k]) for k in keys if k in item))
    for ev in result.get('evidence',[])[:6]:
        rows.append(f"[{ev['id']}] {ev['title']}｜{ev['version']}｜行{ev['start_line']}-{ev['end_line']}\n{ev['excerpt'][:500]}")
    if result.get('owner_gate'):rows.append(result['owner_gate'])
    if result.get('note'):rows.append(result['note'])
    if result.get('workflow') in {'rice','instrumentation','change_impact','decision_log'} or 'conflicts' in result or 'ranking' in result:
        rows.append(json.dumps(result,ensure_ascii=False,indent=1))
    return '\n'.join(rows)


def route(agent, text):
    if not isinstance(text,str) or not text.strip() or len(text.encode('utf-8'))>40000:
        return '请输入有效文本；需求最多4000字符，结构化数据最多40KB。'
    text=text.strip()
    parts=text.split(maxsplit=1);cmd=parts[0];arg=parts[1] if len(parts)>1 else ''
    if not cmd.startswith('/'):
        cmd,arg='/ask',text
    if cmd in ('/help','/start'): return HELP
    if cmd not in ('/ask','/review','/prd','/ui','/accept','/ops') or not arg.strip():return HELP
    try:
        if cmd=='/ops':
            data=json.loads(arg)
            if isinstance(data,dict) and data.get('mode')=='impact':
                if any(not isinstance(data.get(k),dict) or data[k].get('workspace')!=agent.index.workspace for k in ('before','after')):
                    return '拒绝跨工作区的需求变更数据。'
            result=run_product_ops(data)
            text='PMO 产品工具（待人工确认）\n'+json.dumps(result,ensure_ascii=False,indent=1)
        elif cmd=='/ask':text=render(agent.ask(arg))
        elif cmd=='/review':text=render(agent.review(arg))
        else:
            result=agent.prd(arg)
            if cmd=='/ui':result.pop('requirements',None);result.pop('acceptance_tests',None);result.pop('checks',None)
            if cmd=='/accept':result.pop('requirements',None);result.pop('ui_recommendations',None);result.pop('checks',None)
            text=render(result)
        # Keep all messages below 12 KiB; larger bodies are visibly truncated.
        raw=text.encode('utf-8')
        return text if len(raw)<=12000 else raw[:11900].decode('utf-8','ignore')+'\n[内容过长，已截断；请缩小问题或分步请求]'
    except (ValueError, TypeError, KeyError, RecursionError):
        return '输入不符合工作流要求，请参考 /help。未执行任何审批或写入。'


class BotService:
    """Bounded queue and persistent idempotency receipt. Reserve before response:
    a process crash may drop an answer, never blindly resend sensitive content.
    """
    def __init__(self, agent, allowed, ledger_path, *, workers=1):
        self.agent=agent;self.allowed=frozenset(allowed);self.q=Queue(32)
        self.db=sqlite3.connect(str(ledger_path), check_same_thread=False)
        self.lock=threading.Lock()
        self.db.execute('create table if not exists receipts (key text primary key, created_at integer default (unixepoch()))');self.db.commit()
        for _ in range(workers):threading.Thread(target=self._worker,daemon=True).start()
    def accept(self, event, reply):
        if (not isinstance(event,Incoming) or any(not isinstance(v,str) or not v.strip() for v in (*event.route,event.message_id,event.text)) or event.route not in self.allowed or (event.kind=='group' and not event.mentioned)):return 'ignored'
        with self.lock:
            try:
                cur=self.db.execute('insert or ignore into receipts(key) values (?)',(event.key,));self.db.commit()
                if not cur.rowcount:return 'duplicate'
                self.q.put_nowait((event,reply));return 'queued'
            except Full:
                self.db.execute('delete from receipts where key=?',(event.key,));self.db.commit();return 'busy'
    def _worker(self):
        while True:
            event,reply=self.q.get()
            try:reply(route(self.agent,event.text))
            except Exception:logging.getLogger('pmo.bot').warning('Bot response failed; no automatic replay.')
            finally:self.q.task_done()
