"""Offline contracts only; no actual credentials or provider calls."""
import unittest
import tempfile
import json
from pathlib import Path
from pm_agent.live_connectors import fetch_feishu_doc, fetch_dingtalk_doc, ConnectorError
from pm_agent.sources import load_export

class LiveConnectorContracts(unittest.TestCase):
    def test_feishu_read_and_import(self):
        calls=[]
        def fake(url,token):
            calls.append((url,token));return {'code':0,'data':{'content':'合成文档','document_revision_id':7}}
        out=fetch_feishu_doc('ws','doc123','合成标题','fake-token',allowlisted_ids=['doc123'],transport=fake)
        self.assertEqual(calls,[('https://open.feishu.cn/open-apis/docx/v1/documents/doc123/raw_content','fake-token')]);self.assertNotIn('fake-token',json.dumps(out))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.json';p.write_text(json.dumps(out));docs=load_export(p,'ws','feishu');self.assertEqual(docs[0].text,'合成文档')
    def test_reject_unlisted_id(self):
        with self.assertRaises(ConnectorError):fetch_feishu_doc('ws','doc2','title','fake',allowlisted_ids=['doc1'],transport=lambda *_:self.fail('called'))
    def test_reject_url(self):
        with self.assertRaises(ValueError):fetch_feishu_doc('ws','https://evil.test/x','title','fake',allowlisted_ids=[],transport=lambda *_:self.fail('called'))
    def test_reject_error(self):
        with self.assertRaises(ConnectorError):fetch_feishu_doc('ws','doc1','title','fake',allowlisted_ids=['doc1'],transport=lambda *_:{'code':403,'data':{'content':'should not import'}})
    def test_dingtalk_only_read(self):
        calls=[]
        def fake(args):calls.append(args);return {'data':{'markdown':'# 合成文档','revision':2}}
        out=fetch_dingtalk_doc('ws','node23','title',allowlisted_ids=['node23'],runner=fake)
        self.assertEqual(calls,[['dws','doc','+fetch','--node','node23','--format','json']]); self.assertEqual(out['documents'][0]['text'],'# 合成文档')
    def test_dingtalk_missing_body(self):
        with self.assertRaises(ConnectorError):fetch_dingtalk_doc('ws','node23','title',allowlisted_ids=['node23'],runner=lambda _:{'data':{'foo':'x'}})
    def test_dingtalk_flag_injection(self):
        with self.assertRaises(ValueError):fetch_dingtalk_doc('ws','--debug','title',allowlisted_ids=['--debug'],runner=lambda _:self.fail('called'))
    def test_dingtalk_provider_error(self):
        with self.assertRaises(ConnectorError):fetch_dingtalk_doc('ws','node23','title',allowlisted_ids=['node23'],runner=lambda _:{'success':False,'content':'not imported'})
