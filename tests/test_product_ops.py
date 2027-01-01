import copy
import json
import unittest
from pathlib import Path
from pm_agent.product_ops import run_product_ops,rice,instrumentation,impact,decisions
import test_agent

ROOT=Path(__file__).resolve().parents[1]
def fixture(name):return json.loads((ROOT/'demo'/f'ops_{name}.json').read_text(encoding="utf-8"))
class ProductOpsTests(unittest.TestCase):
    def test_rice_calc_and_missing(self):
        out=run_product_ops(fixture('rice'))
        self.assertEqual([r['id'] for r in out['ranked']],['D1','D2'])
        self.assertEqual(out['ranked'][0]['score'],'210.0000')
        self.assertEqual(out['ranked'][1]['score'],'90.0000')
        self.assertEqual(out['unscored'][0]['id'],'D3')
        self.assertIn('reach',out['unscored'][0]['missing'])
    def test_rice_zero_and_boolean(self):
        f=fixture('rice');f['candidates'][0]['effort']=0;f['candidates'][1]['reach']=True
        out=run_product_ops(f)
        self.assertEqual(out['ranked'],[])
        self.assertEqual(len(out['unscored']),3)
    def test_rice_units_mandatory(self):
        f=fixture('rice');f['reach_unit']=''
        with self.assertRaises(ValueError):run_product_ops(f)
    def test_rice_tie(self):
        f=fixture('rice');f['candidates'][1]={**f['candidates'][0],'id':'other'}
        self.assertEqual([r['rank'] for r in run_product_ops(f)['ranked']],[1,1])
    def test_metrics_no_invent_target(self):
        out=run_product_ops(fixture('metrics'))
        self.assertIsNone(out['metrics'][0]['target'])
        self.assertEqual(out['metrics'][0]['status'],'PROPOSED')
        self.assertIn('M1: target not provided',out['gaps'])
    def test_metrics_unknown_event_missing_denominator(self):
        f=fixture('metrics');m=f['spec']['metrics'][0];m['events']=['unknown'];m['denominator']=''
        out=run_product_ops(f)
        self.assertTrue(any('denominator missing' in g for g in out['gaps']))
        self.assertTrue(any('events missing' in g for g in out['gaps']))
    def test_metrics_declared_not_verified(self):
        f=fixture('metrics');m=f['spec']['metrics'][0];m['target']='合成目标';m['target_basis']='合成演示';m['approval']={'by':'example','at':'2027-01-01','reference':'fictional'}
        out=run_product_ops(f)
        self.assertEqual(out['metrics'][0]['status'],'DECLARED_CONFIRMED')
        self.assertFalse(out['metrics'][0]['approval_verified'])
        f['spec']['events'][0]['properties'][0]['classification']='personal'
        out=run_product_ops(f)
        self.assertEqual(out['metrics'][0]['status'],'PROPOSED')
        self.assertTrue(any('privacy/access' in g for g in out['gaps']))
    def test_impact_propagates(self):
        out=run_product_ops(fixture('impact'))
        self.assertEqual(out['impacted_requirements'],['P01','P06'])
        self.assertEqual(out['impacted_ui'],['UI01','UI05'])
        self.assertEqual([r['id'] for r in out['regression_cases']],['AT01','AT03','AT07','AT08'])
    def test_impact_unchanged(self):
        f=fixture('impact');out=impact(f['before'],f['before'])
        self.assertEqual(out['status'],'NO_STRUCTURAL_CHANGE')
        self.assertFalse(out['regression_cases'])
    def test_impact_cross_workspace(self):
        f=fixture('impact');f['after']['workspace']='other'
        with self.assertRaises(ValueError):run_product_ops(f)
    def test_impact_removed_uses_old_edges(self):
        f=fixture('impact');f['after']['acceptance_tests']=[x for x in f['after']['acceptance_tests'] if x['id']!='AT07']
        out=run_product_ops(f)
        self.assertIn({'id':'AT07','status':'REMOVED_REVIEW_REQUIRED'},out['regression_cases'])
    def test_impact_dangling_ref(self):
        f=fixture('impact');f['after']['ui_recommendations'][0]['depends_on']=['not-present']
        with self.assertRaises(ValueError):run_product_ops(f)
    def test_decisions_detect_exact_conflict(self):
        out=run_product_ops(fixture('decisions'))
        self.assertEqual(out['conflicts'][0]['ids'],['C1','C2'])
        self.assertEqual(len(out['unresolved']),2)
    def test_decisions_superseded_no_conflict(self):
        f=fixture('decisions');f['records'][1]['status']='SUPERSEDED'
        self.assertFalse(run_product_ops(f)['conflicts'])

class ProductOpsHTTPTests(unittest.TestCase):
    def setUp(self):
        test_agent.HTTPTests.setUp(self)
    def tearDown(self):
        test_agent.HTTPTests.tearDown(self)
    def call(self,*args,**kwargs):
        return test_agent.HTTPTests.call(self,*args,**kwargs)
    def test_tools_demo_in_web(self):
        with self.call('/') as response:
            page=response.read().decode()
            self.assertIn('产品运营工具箱',page)
            self.assertIn('筛选使用率',page)
            self.assertNotIn('__OPS_EXAMPLES__',page)
    def test_ops_api(self):
        with self.call('/api/run',{'mode':'ops','payload':fixture('rice')}) as response:
            self.assertEqual(json.load(response)['ranked'][0]['score'],'210.0000')
