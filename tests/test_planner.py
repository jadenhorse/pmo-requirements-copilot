import copy
import unittest
from pathlib import Path
from pm_agent.__main__ import build
from pm_agent.workflow import PMCopilot

ROOT=Path(__file__).resolve().parents[1]
def make_index():
    return build(ROOT/'demo/wiki','demo',ROOT/'demo/exports/feishu.json',ROOT/'demo/exports/dingtalk.json').index

def fixture(request):
    e=request['evidence'][0]
    return {"requirements":[{"id":"P01","title":"验证筛选","proposal":"建议增加状态筛选","open_question":"确认默认值",
                "citations":[{"evidence_id":e["id"],"quote":e["excerpt"][:20]}]}],
            "ui_recommendations":[{"id":"UI01","proposal":"建议增加筛选条","rationale":"确认交互","depends_on":["P01"]}],
            "acceptance_tests":[{"id":"AT01","given":"测试数据","when":"筛选","then":"检查结果","covers":["P01","UI01"]}]}

class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.index=make_index()
    def check(self,provider):
        return PMCopilot(self.index,provider).prd("采购审批状态筛选")
    def test_default(self):
        self.assertEqual(PMCopilot(self.index).prd("采购审批")["planner"]["mode"],"offline_rules")
    def test_pass(self):
        actual=self.check(fixture)
        self.assertEqual(actual["planner"]["mode"],"injected_model_proposal")
        self.assertEqual(actual["requirements"][0]["status"],"PROPOSED")
        self.assertEqual(actual["requirements"][0]["title"],"验证筛选")
    def test_unknown_reference(self):
        def provider(req):
            f=fixture(req)
            f["requirements"][0]["citations"][0]["evidence_id"]="E999"
            return f
        self.assertEqual(self.check(provider)["planner"]["mode"],"offline_fallback")
    def test_unanchored_quote(self):
        def provider(req):
            f=fixture(req);f["requirements"][0]["citations"][0]["quote"]="nonexistent text"
            return f
        self.assertEqual(self.check(provider)["planner"]["mode"],"offline_fallback")
    def test_extra_fact_or_action_field_refused(self):
        def provider(req):
            f=fixture(req);f["requirements"][0]["facts"]="unverified claim"
            return f
        self.assertEqual(self.check(provider)["planner"]["mode"],"offline_fallback")
    def test_unknown_coverage(self):
        def provider(req):
            f=fixture(req);f["acceptance_tests"][0]["covers"]=["P99"]
            return f
        self.assertEqual(self.check(provider)["planner"]["mode"],"offline_fallback")
    def test_mutation_cannot_forge_evidence(self):
        def provider(req):
            req["evidence"][0]["excerpt"]="fake citation"
            return fixture(req)
        self.assertEqual(self.check(provider)["planner"]["mode"],"offline_fallback")
    def test_provider_error_no_secret(self):
        def provider(req):
            raise RuntimeError("secret")
        result=self.check(provider)
        self.assertNotIn("secret",str(result["planner"]))
        self.assertEqual(result["planner"]["mode"],"offline_fallback")
    def test_empty_evidence_skips(self):
        from pm_agent.index import WikiIndex
        invoked=[]
        result=PMCopilot(WikiIndex([], "demo"), lambda x: invoked.append(x)).prd("unrelated")
        self.assertEqual(result["planner"]["mode"],"offline_fallback")
        self.assertEqual(invoked,[])
