from collections import defaultdict
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from PIL import Image

from image_mac import prompts, run
from image_mac.report import summarize
from image_mac.wire import Wire, stable_seed


def tool(i):
    return dict(id=str(i), type='function', function=dict(name='calculator', arguments='{"expression":"2+2"}'))


class Alignment(unittest.IsolatedAsyncioTestCase):
    async def replay(self, replies, mode="react", *, real_tool=False):
        with tempfile.TemporaryDirectory() as tmp:
            data=Path(tmp)
            bench='HR_Bench'
            sample=data/'data'/bench/'evaluation'/'dataset.jsonl'
            sample.parent.mkdir(parents=True)
            sample.write_text('{}')
            image=data/'images'/bench/'images'/'x.jpg'
            image.parent.mkdir(parents=True)
            Image.new('RGB',(128,128),'gray').save(image)
            row=dict(idx=1,question='Choose.',type='multi-choice',choices=['one','two'],answer='one',images=['x.jpg'])
            args=SimpleNamespace(data=data,bench=bench,mode=mode,seed=42,client_parser=None,
                                 model='Qwen3.5-9B',url='http://localhost:8000/v1',out=data/'out',
                                 limit=None,local_tools=True,offline_tools=False)
            from contextlib import nullcontext
            generator=AsyncMock(side_effect=replies)
            execution=nullcontext() if real_tool else patch.object(run.ImageAgent,'_call_tool',return_value={'result':4})
            with patch.dict(os.environ,MUSE_SHARED_GPU='0'), patch.dict(run.SPLITS,{bench:1}), \
                 patch.object(run,'examples',return_value='Examples.'), patch.object(run,'rows',return_value=[row]), patch.object(run,'metadata',return_value=defaultdict(dict)), \
                 patch.object(run,'verified',return_value=True), patch.object(run.Wire,'verify_ordered_template',AsyncMock()), patch.object(run.Wire,'generation',generator), \
                 execution as execute:
                await run.run(args)
            path=next(args.out.glob('*-1.json'))
            protocol=json.loads((args.out/'protocol.json').read_text())
            if mode!='notool':
                self.assertEqual(protocol['on_limit'],'fresh_with_notool_seed')
                self.assertEqual(protocol['on_length'],'failed_step_feedback')
            if mode=='react':self.assertTrue(summarize(args.out)[5].endswith('/revised'))
            return json.loads(path.read_text()), generator.await_args_list, (execute.call_count if execute else None)

    async def test_truncated_native_reply_is_discarded(self):
        partial=({'content':'unfinished','tool_calls':[tool(1)]},'length')
        row, calls, executed=await self.replay([partial,partial,({'content':json.dumps(dict(tool='ReturnAnswer',args={'answer':'A'}))},'stop')])
        self.assertEqual(executed,0)
        self.assertEqual(row['termination'],'answer')
        self.assertEqual(row['action_rounds'],3)
        self.assertTrue(row['score'])
        self.assertEqual([c.args[2] for c in calls],[stable_seed(42,'HR_Bench:1',i,'react') for i in range(3)])
        self.assertEqual(calls[1].args[0][-2],{'role':'user','content':run.REACT_FAILURE})
        self.assertNotIn('unfinished',str(calls[1].args[0]))

    async def test_budget_fresh(self):
        row,calls,executed=await self.replay([*[(dict(content=json.dumps(dict(tool='calculator',args={'expression':'2+2'}))),'stop')]*20,
                                              ({'content':'Answer: A'},'stop')])
        self.assertEqual(executed,20)
        self.assertEqual(row['termination'],'fresh')
        self.assertTrue(row['forced'] and row['score'])
        self.assertEqual(calls[-1].args[0][0],dict(role='system',content=prompts.FRESH))
        self.assertEqual(len(calls[-1].args[0]),2)
        self.assertEqual(calls[-1].args[1:],(.1,stable_seed(42,'HR_Bench:1','notool'),10000,'notool'))
        self.assertEqual(calls[-1].kwargs,{})

    async def test_limit_after_lengths_and_incomplete_fresh(self):
        row,calls,executed=await self.replay([({'content':'Answer: A'},'length')]*21)
        self.assertEqual((executed,len(calls)),(0,21))
        self.assertEqual(row['termination'],'Incomplete no-tool reply: length')
        self.assertTrue(row['forced'])

    async def test_failed_recovery_costs_one_turn_and_single_fresh(self):
        skip=(dict(content='NO_ALTERNATIVE'),'stop')
        for mode in ('v3-lanes','v3-fixed','v3-program-g','v3-joint-n','v3-stop'):
            row,calls,n=await self.replay([skip]*140+[(dict(content='abc'),'length')], mode)
            self.assertEqual((n,row['action_rounds'],row['forced']),(0,20,True))
            self.assertEqual(len(calls),141)
            self.assertIn('Action failed:',str(calls[7].args[0]))
            self.assertEqual(calls[-1].args[1:],(.1,stable_seed(42,'HR_Bench:1','notool'),10000,'notool'))
            self.assertNotIn('Action failed:',str(calls[-1].args[0]))

    async def test_dispatch_missing_args(self):
        row,calls,n=await self.replay([({'content':'{"tool":"calculator","args":{}}'},'stop'),
                                      ({'content':'{"tool":"ReturnAnswer","args":{"answer":"A"}}'},'stop')])
        self.assertEqual((n,row['action_rounds']),(1,2))

    async def test_program_recovery_real_repeat_and_invalid_arguments(self):
        skip=({'content':'NO_ALTERNATIVE'},'stop')
        def calc(args):
            return ({'tool_calls':[{'function':dict(name='calculator',arguments=json.dumps(args))}]},'tool_calls')
        call=calc({'expression':'2+2'})
        replies=[]
        for repair in [call,call,calc({}),({'content':'Answer: A'},'stop')]:
            replies.extend([skip]*6+[repair])
        row,calls,_=await self.replay(replies,'v3-program-g',real_tool=True)
        self.assertEqual((row['action_rounds'],row['forced'],row['score']),(4,False,True))
        observations=[m['content'] for m in calls[-1].args[0] if m['role']=='tool']
        self.assertEqual(len(observations),3)
        self.assertEqual(observations[0],observations[1])
        self.assertIn('4',observations[0])
        self.assertIn('expression',observations[2])
        self.assertIn('required',observations[2])

    async def test_tool_oom_is_one_failed_action(self):
        from tool.base_tool import TOOL_REGISTRY
        for mode in ('react','v3-lanes','v3-program-g'):
            if mode=='react':
                replies=[(dict(content=json.dumps(dict(tool=name,args=args))),'stop') for name,args in
                         [('calculator',{'expression':'2+2'}),('ReturnAnswer',{'answer':'A'})]]
            else:
                skip=(dict(content='NO_ALTERNATIVE'),'stop')
                replies=[skip]*6+[(dict(tool_calls=[tool(0)]),'tool_calls')]+[skip]*6+[(dict(content='Answer: A'),'stop')]
            with patch.object(TOOL_REGISTRY['calculator'],'call',side_effect=RuntimeError('CUDA out of memory')) as invoke:
                row,calls,_=await self.replay(replies,mode,real_tool=True)
                invoke.assert_called_once()
            self.assertEqual((row['action_rounds'],row['forced'],row['score']),(2,False,True))
            self.assertIn('CUDA out of memory',str(calls[-1].args[0]))

    def test_depth_does_not_mistake_oom_for_absent_object(self):
        from tool.base_tool import TOOL_REGISTRY
        loc=Mock()
        loc.return_value.call.return_value={'error':'CUDA out of memory'}
        with patch.dict(TOOL_REGISTRY,localize_objects=loc):
            result=TOOL_REGISTRY['estimate_object_depth']().call({'image':'img_0','object':'bird'})
        self.assertIn('CUDA out of memory',result['error'])
        loc.return_value.call.assert_called_once()

    async def test_every_arm_matches_direct_notool_when_interrupted(self):
        fresh=(dict(content='Answer: A'),'stop')
        direct,expected,_=await self.replay([fresh],'notool')
        self.assertEqual((len(expected),direct['forced'],direct['action_rounds']),(1,False,0))
        for mode in ('react',*run.MAC_MODES):
            with self.subTest(mode=mode):
                row,calls,_=await self.replay([TimeoutError('service down'),fresh],mode)
                self.assertEqual((len(calls),row['forced'],row['answer']),(2,True,direct['answer']))
                self.assertEqual(calls[-1],expected[0])
                failed,calls,_=await self.replay([TimeoutError('service down'),(dict(content='Answer: A'),'length')],mode)
                self.assertEqual((len(calls),failed['forced']),(2,True))
                self.assertNotIn('score',failed)
                self.assertEqual(calls[-1],expected[0])
        failed,calls,_=await self.replay([TimeoutError('service down')],'notool')
        self.assertEqual((len(calls),failed['forced']),(1,False))
        self.assertNotIn('score',failed)

    async def test_single_failed_fallback(self):
        row,calls,n=await self.replay([RuntimeError('context exhausted'),TimeoutError('offline')])
        self.assertEqual((row['forced'],len(calls),n),(True,2,0))
        self.assertEqual(row['termination'],'offline')

    async def test_independent_completions_are_sorted(self):
        w=Wire('http://localhost:8000/v1','test',Mock())
        self.addAsyncCleanup(w.http.aclose)
        w.post=AsyncMock(side_effect=[{'tokens':[2]},dict(choices=[
            dict(index=i,finish_reason='stop',message={'content':str(i)}) for i in [2,0,3,1]])])
        result=await w.generation([], .8, 42,10000,'native_planner',n=4)
        self.assertEqual(w.post.await_args.args[1]['n'],4)
        self.assertEqual([m['content'] for m,_ in result],list('0123'))

    async def test_partial_batch_does_not_count_as_four(self):
        w=Wire('http://localhost:8000/v1','test',Mock())
        self.addAsyncCleanup(w.http.aclose)
        w.post=AsyncMock(side_effect=[{'tokens':[2]},dict(choices=[{'index':i} for i in [0,1,1,3]])])
        with self.assertRaisesRegex(ValueError,'duplicate completion indices'):
            await w.generation([], .8, 42,10000,'native_planner',n=4)

    def test_ignore_archived_react(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)
            (path/'protocol.json').write_text(json.dumps({'mode':'react','profile':'aligned'}))
            self.assertIsNone(summarize(path))

    async def test_normal_submission(self):
        row,calls,executed=await self.replay([(dict(content=json.dumps(dict(tool='ReturnAnswer',args={'answer':'B'}))),'stop')])
        self.assertEqual((len(calls),executed),(1,0))
        self.assertFalse(row['score'])
        self.assertFalse(row['forced'])
        self.assertEqual(row['termination'],'answer')

    async def test_single_json_history_and_submission(self):
        action = '{"tool":"calculator","args":{"expression":"2+2"}}'
        answer = '{"tool":"ReturnAnswer","args":{"answer":"A"}}'
        row,calls,n=await self.replay([
            ({'content':'I will check the sum.\n'+action},'stop'),
            ({'content':answer},'stop')])
        self.assertEqual(n,1)
        self.assertTrue(row['score'])
        self.assertEqual(row['action_rounds'],2)
        history=calls[1].args[0]
        self.assertEqual(history[2],dict(role='assistant',content='I will check the sum.\n'+action))
        self.assertEqual(history[3]['content'],'Result: 4')
        self.assertIsNone(calls[1].kwargs['tools'])
        self.assertEqual(history[-1]['content'],run.react_json.OUTPUT)
        self.assertNotIn('Answer: [single capital letter]',str(history))

    async def test_single_json_rejects_mixed_actions(self):
        call = '{"tool":"calculator","args":{"expression":"2+2"}}'
        answer = '{"tool":"ReturnAnswer","args":{"answer":"A"}}'
        invalid = [call+'\n'+call, call+'\n'+answer,answer+'\n'+call,
                   '['+call+']',call+answer,answer+'\nmore text','Answer: A',
                   '{"tool":"ReturnAnswer","args":{"answer":"AB"}}',
                   '{"tool":"ReturnAnswer","args":{"answer":"Z"}}',
                   '{"tool":"calculator","args":{"expression":"2+2","tool":"ocr"}}',
                   '{"tool":"calculator","tool":"ReturnAnswer","args":{"answer":"A"}}']
        replies = [({'content':v},'stop') for v in invalid]
        replies.extend([({'tool_calls':[tool(1)]},'tool_calls'),
                        ({'content':call},'length'),({'content':answer},'stop')])
        row,calls,n=await self.replay(replies)
        self.assertEqual(n,0)
        self.assertTrue(row['score'])
        self.assertEqual(row['action_rounds'],len(replies))
        self.assertTrue(calls[1].args[0][-2]['content'].startswith(run.react_json.INVALID))
        self.assertEqual(calls[-1].args[0][-2]['content'],run.REACT_FAILURE)
        self.assertEqual([c.args[2] for c in calls],
                         [stable_seed(42,'HR_Bench:1',i,'react') for i in range(len(replies))])

    async def test_single_json_fresh_preserves_notool_prompt(self):
        row,calls,n=await self.replay([({'content':'[]'},'stop')]*20+
                                        [({'content':'Answer: A'},'stop')])
        self.assertEqual(n,0)
        self.assertTrue(row['score'] and row['forced'])
        self.assertIn('Answer: [single capital letter]',str(calls[-1].args[0]))
        self.assertNotIn('ReturnAnswer',str(calls[-1].args[0]))
        self.assertEqual(calls[-1].args[2],stable_seed(42,'HR_Bench:1','notool'))
