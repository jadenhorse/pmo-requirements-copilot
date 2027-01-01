import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, MagicMock
from pm_agent.__main__ import build
from pm_agent.bot import Incoming, BotService, route, config
from pm_agent.bot_platforms import feishu_event,dingtalk_event,dingtalk_reply


def feishu(kind='group',mentioned=True,tenant='t'):
    return NS(header=NS(tenant_key='t'),event=NS(sender=NS(sender_type='user',is_agent=False,tenant_key=tenant,sender_id=NS(open_id='u')),message=NS(message_type='text',chat_id='c',message_id='m',chat_type=kind,content=json.dumps({'text':'@_user_1 /ask 审批数据权限'}),mentions=[NS(key='@_user_1',id=NS(open_id='bot' if mentioned else 'other'))])))


def ding(**kw):
    return dict({'chatbotCorpId':'t','senderCorpId':'t','senderStaffId':'u','conversationId':'c','msgId':'m','conversationType':'2','msgtype':'text','text':{'content':' /ask 审批权限 '},'isInAtList':True,'sessionWebhook':'https://oapi.dingtalk.com/robot/sendBySession?session=synthetic','sessionWebhookExpiredTime':90000},**kw)

class BotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.agent=build('demo/wiki','demo','demo/exports/feishu.json','demo/exports/dingtalk.json')
    def test_feishu_group_and_tenant(self):
        e=feishu_event(feishu(),'bot');self.assertEqual(e.route,('feishu','t','c','u','group'));self.assertTrue(e.mentioned);self.assertEqual(e.text,'/ask 审批数据权限')
        self.assertFalse(feishu_event(feishu(mentioned=False),'bot').mentioned);self.assertIsNone(feishu_event(feishu(tenant='other'),'bot'))
    def test_feishu_reject_agent_and_non_text(self):
        p=feishu();p.event.sender.is_agent=True;self.assertIsNone(feishu_event(p,'bot'));p=feishu();p.event.message.message_type='image';self.assertIsNone(feishu_event(p,'bot'))
    def test_ding_group_and_tenant(self):
        e=dingtalk_event(ding());self.assertEqual(e.route,('dingtalk','t','c','u','group'));self.assertTrue(e.mentioned)
        self.assertIsNone(dingtalk_event(ding(senderCorpId='external')));self.assertFalse(dingtalk_event(ding(isInAtList=False)).mentioned)
        self.assertIsNone(dingtalk_event(ding(msgtype='image')))
    def test_evidence_and_draft(self):
        q=route(self.agent,'/ask 审批数据权限'); self.assertIn('EVIDENCE_FOUND',q);self.assertIn('行',q)
        p=route(self.agent,'/prd 采购审批需要筛选和提醒');self.assertIn('P05',p);self.assertIn('验收方案',p);self.assertIn('待人工确认',p)
        self.assertIn('UI建议',route(self.agent,'/ui 采购审批列表筛选'));self.assertIn('AT01',route(self.agent,'/accept 采购审批'))
    def test_ops_and_cross_workspace(self):
        r=route(self.agent,'/ops '+Path('demo/ops_rice.json').read_text());self.assertIn('210',r);self.assertIn('90',r)
        r=route(self.agent,'/ops '+Path('demo/ops_decisions.json').read_text());self.assertIn('自然时长',r);self.assertIn('工作时长',r)
        p=json.loads(Path('demo/ops_impact.json').read_text());p['after']['workspace']='other';self.assertIn('拒绝跨工作区',route(self.agent,'/ops '+json.dumps(p,ensure_ascii=False)))
    def test_bad_command_and_bounded(self):
        self.assertIn('/ask 业务问题',route(self.agent,'/unknown'))
        self.assertIn('不符合',route(self.agent,'/ops {invalid'))
        self.assertIn('有效文本',route(self.agent,'A'*40001))
    def test_allowlist_dedup_across_restart(self):
        good=feishu_event(feishu(),'bot');unmentioned=feishu_event(feishu(mentioned=False),'bot');received=[]
        with tempfile.TemporaryDirectory() as tmp:
            ledger=Path(tmp)/'receipt.sqlite';svc=BotService(self.agent,{good.route},ledger)
            self.assertEqual(svc.accept(unmentioned,received.append),'ignored')
            unknown=Incoming('feishu','t','wrong','u','group','m','question',True)
            self.assertEqual(svc.accept(unknown,received.append),'ignored')
            self.assertEqual(svc.accept(good,received.append),'queued');svc.q.join();self.assertEqual(len(received),1)
            self.assertEqual(svc.accept(good,received.append),'duplicate')
            svc2=BotService(self.agent,{good.route},ledger,workers=0);self.assertEqual(svc2.accept(good,received.append),'duplicate')
    def test_config_default_deny(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'config.json';path.write_text(json.dumps({'allow':[]}))
            with self.assertRaises(ValueError):config(path)
            path.write_text(json.dumps({'allow':[{'platform':'feishu','tenant':'t','chat':'c','sender':'u','kind':'group'}]}))
            with self.assertRaises(ValueError):config(path)
            path.write_text(json.dumps({'feishu_bot_open_id':'bot','allow':[{'platform':'feishu','tenant':'t','chat':'c','sender':'u','kind':'group'}]}));self.assertEqual(config(path)[1],'bot')
    def test_dingtalk_reply_safe_destination(self):
        opener=MagicMock();opener.open.return_value.__enter__.return_value.read.return_value=b'{"errcode":0}'
        dingtalk_reply(ding(),'draft',opener=opener,clock=lambda:30);self.assertEqual(opener.open.call_count,1)
        for url in ['http://oapi.dingtalk.com/robot/sendBySession?session=x','https://evil.example/robot/sendBySession?session=x','https://oapi.dingtalk.com/other?session=x','https://oapi.dingtalk.com@evil.example/robot/sendBySession?session=x']:
            with self.assertRaises(RuntimeError):dingtalk_reply(ding(sessionWebhook=url),'draft',opener=opener,clock=lambda:30)
        with self.assertRaises(RuntimeError):dingtalk_reply(ding(),'draft',opener=opener,clock=lambda:100)
        self.assertEqual(opener.open.call_count,1)

if __name__=='__main__':unittest.main()
