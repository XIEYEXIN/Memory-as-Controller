import json
import unittest
from unittest.mock import AsyncMock, Mock


from image_mac import prompts, stop
from image_mac.controller import Selector
from image_mac.review_history import ReviewHistory
from scripts.preview_react import examples

TOOLS = examples()[0]
SCHEMAS = {f['function']['name']:f['function'] for f in TOOLS}
CONTEXT = [dict(role='system',content='Tools'),dict(role='user',content=[dict(type='image')])]
CHECK = dict(check=True,evaluation='The sign is partly obscured.',gap='Read its last word.',tool='ocr')
ALLOW = dict(check=False,evaluation='The word is clear.',gap=None,tool=None)
TOOL = dict(tool='ocr',args=dict(image='img_0'))
NATIVE = dict(content='Read this.',tool_calls=[dict(function=dict(name='ocr',arguments=json.dumps(TOOL['args'])))])
SKIP = dict(content='NO_ALTERNATIVE')
A,B = (dict(content='Answer: '+letter) for letter in 'AB')


class Stop(unittest.IsolatedAsyncioTestCase):
    def setup_selector(self, base=None, checks=(), tool=TOOL, n=1, g=1):
        self.requests = []
        answers = iter(checks)

        async def generate(m,temp,seed,budget,stage,**kw):
            self.requests.append((stage,m,kw))
            if stage == 'native_planner':
                return next(self.proposals),'stop'
            if stage == 'answer_gap':
                self.assertNotIn('Reference example',str(m))
                self.assertEqual(kw['schema'],stop.review_format(SCHEMAS))
                data = next(answers)
                if data == 'truncated':
                    return dict(content=json.dumps(ALLOW)),'length'
            elif stage == 'gap_tool':
                self.assertEqual(temp,.5)
                self.assertNotIn('tools',kw)
                self.assertEqual(kw['schema'],stop.tool_format(SCHEMAS))
                data = tool
            else:
                self.assertIn(stage,['evidence','consistency'])
                self.assertNotIn(CHECK['evaluation'],str(m))
                data = dict(score=n if stage=='evidence' else g,
                            evaluation='This is a check.',suggestion='Read the sign.')
            return dict(content=json.dumps(data)),'stop'

        self.wire = Mock(generation=generate,logits=AsyncMock(return_value=base))
        self.sel = Selector(self.wire,'v3-stop',42,'test','Panel?','AB','Reference example')

    async def choose(self,items,remaining=20,repair=None):
        self.proposals = iter(items+[SKIP]*(6-len(items))+[repair])
        result = await self.sel.choose([],CONTEXT,TOOLS,20-remaining,remaining)
        self.pool = [e.kwargs for e in self.wire.emit.call_args_list if e.args[0]=='pool'][-1]
        return result

    def stage(self,name):
        return [m for key,m,_ in self.requests if key==name]

    async def test_mixed_veto_beats_any_prior_and_independent_allow(self):
        self.setup_selector([-.01,-5,-3],[CHECK,ALLOW])
        action,_ = await self.choose([A,NATIVE,B])
        self.assertEqual(action['args']['answer'],'B')
        self.assertEqual(self.pool['combined'],[None,-3,-1])
        inputs=[json.loads(q[1]['content'][-1]['text']) for q in self.stage('answer_gap')]
        self.assertEqual([row['candidates'][0]['candidate_id'] for row in inputs],['0','2'])
        self.assertTrue(all(len(row['candidates'])==1 for row in inputs))
        self.assertFalse(self.stage('gap_tool'))

    async def test_mixed_veto_selects_existing_tool(self):
        self.setup_selector([-.01,-5],[CHECK])
        self.assertEqual((await self.choose([A,NATIVE]))[0],TOOL)
        self.assertEqual(self.sel.selected_text,NATIVE['content'])
        self.assertFalse(self.stage('gap_tool'))

    async def test_mixed_missing_is_not_approval(self):
        self.setup_selector([-.1,-.5],['truncated',dict(CHECK,gap=None)])
        self.assertEqual((await self.choose([A,NATIVE]))[0],TOOL)
        self.assertEqual(self.pool['combined'],[-.1,1.5])
        self.assertEqual(self.pool['grades'][0],{'gap':None})

    async def test_only_base_winner_reviewed_and_no_switch(self):
        self.setup_selector([-.8,-.1],[ALLOW])
        answer,_ = await self.choose([A,B])
        self.assertEqual(answer['args']['answer'],'B')
        self.assertEqual(self.sel.selected_text,B['content'])
        self.assertEqual(self.pool['grades'],[None,{'gap':ALLOW}])
        self.assertEqual(len(self.stage('answer_gap')),1)
        self.assertFalse(self.stage('gap_tool'))

    async def test_force_once_and_no_second_check(self):
        self.setup_selector([-.25,-.25],[CHECK])
        action,review = await self.choose([A,B])
        self.assertEqual(action,TOOL)
        self.assertEqual(self.pool['initial'],0)
        self.assertEqual(set(review),{'evidence','consistency'})
        self.assertEqual(self.sel.selected_text,'')
        self.assertIn(CHECK['gap'],self.stage('gap_tool')[0][-1]['content'])
        self.assertEqual((await self.choose([B],19))[0]['args']['answer'],'B')
        self.assertEqual(self.pool['skip_gap'],'already_checked')
        self.assertEqual(len(self.stage('answer_gap')),1)
        self.assertEqual(len(self.stage('gap_tool')),1)

    async def test_force_rejected_returns_original(self):
        for n,g in [(1,0),(-1,1),(1,None),(None,1)]:
            self.setup_selector([-.8,-.1],[CHECK],n=n,g=g)
            answer,review = await self.choose([A,B])
            self.assertEqual(answer['args']['answer'],'B')
            self.assertEqual(review,{'gap':CHECK})
            self.assertEqual(len(self.stage('gap_tool')),1)
            self.assertEqual(len(self.stage('evidence')),1)
            self.assertEqual(len(self.stage('consistency')),1)

    async def test_invalid_output_or_budget(self):
        bad_calls=[dict(tool='ReturnAnswer',args={'answer':'B'}),[TOOL],dict(tool='ocr',args={}),
                   dict(tool='ocr',args=dict(image='img_0',unknown=0)),'NO_ALTERNATIVE']
        for bad in bad_calls:
            self.setup_selector(checks=[CHECK],tool=bad)
            self.assertEqual((await self.choose([A]))[0]['args']['answer'],'A')
            self.assertFalse(self.stage('evidence'))
        self.setup_selector()
        self.assertEqual((await self.choose([A],1))[0]['args']['answer'],'A')
        self.assertFalse(self.stage('answer_gap'))
        self.wire.logits.assert_not_awaited()

    async def test_bad_gap_once_and_null(self):
        self.setup_selector(checks=[dict(CHECK,tool='unknown'),dict(ALLOW,tool='ocr')])
        action,review = await self.choose([A])
        self.assertEqual(review,dict(gap=None))
        self.assertEqual(len(self.stage('answer_gap')),1)
        self.assertEqual(action['args']['answer'],'A')
        self.assertFalse(self.stage('gap_tool'))

    async def test_recovery(self):
        for items,reason in [([], 'no_legal_candidates'),([NATIVE],'all_applicable_negative'),
                             ([A,NATIVE],'all_applicable_negative')]:
            self.setup_selector([-.01,-2],[CHECK],n=-1,g=-1)
            action,review=await self.choose(items,repair=B)
            self.assertEqual(self.pool['recovery'],reason)
            self.assertEqual(action['args']['answer'],'B')
            self.assertIsNone(review)
            self.assertEqual(len(self.stage('native_planner')),7)

    async def test_only_successful_evidence_and_images(self):
        self.setup_selector(checks=[ALLOW])
        view=ReviewHistory(history=[dict(error='PRIVATE')],images=[dict(type='image')],
                           information=[dict(observation='Generated img_1',attachments=[1])],
                           available_image_ids=['img_0','img_1'])
        call=dict(tool='ReturnAnswer',args={'answer':'A'})
        await self.sel.grade(call,SCHEMAS,view,1,19,'normal',0)
        system,user=self.stage('answer_gap')[0]
        self.assertNotIn('PRIVATE',str(user))
        self.assertNotIn(prompts.S_VISUAL,system['content'])
        self.assertEqual(user['content'][0],view.images[0])
        data=json.loads(user['content'][-1]['text'])
        self.assertEqual(data['available_image_ids'],view.available_image_ids)
        self.assertEqual(data['information'],view.information)
        self.assertEqual(data['available_tools'],list(SCHEMAS.values()))
