"""Real native planner + LangGraph + Jupyter with synthetic replies and no GPU."""
import asyncio
import json
import os
from pathlib import Path

from PIL import Image
import pytest

from test_lanes import fixture, raw, grade, SHOW, TIME, A, STOP, LENGTH


@pytest.mark.skipif(os.environ.get('SPATIAL_TEST_KERNEL')!='1', reason='Opt-in real Jupyter process')
@pytest.mark.parametrize('action',[SHOW,TIME,dict(tool='vlm.ask_with_thinking',
                                                args=dict(visual_input='InputImages[0]',question='What is shown?'))])
@pytest.mark.parametrize('variant',['v3-lanes','v3-fixed'])
def test_kernel(action,monkeypatch,tmp_path,variant):
    from spatial_agent.workflow import SpatialAgentWorkflow
    from spatial_agent.tools import ToolsModule
    from spatial_agent.mac.storage import iter_events
    monkeypatch.setattr(ToolsModule, 'TOOL_NAMES', ('Graph','Time','Mask','Geometry','Draw'))
    requests=[]
    monkeypatch.setenv("PYTHONPATH",str(Path(__file__).parent)+os.pathsep+os.environ.get("PYTHONPATH",""))
    class Synthetic:
        async def generate(self,messages,**kwargs):
            purpose=kwargs['purpose']
            requests.append((purpose,messages))
            if purpose=='planning':
                text='Check the target first.'
            elif purpose.endswith('_evaluator'):
                text=json.dumps(grade(1))
            else:
                observed=any('Execution Feedback ===' in str(m['content']) for m in messages)
                text=raw(A if observed else action)
            return text,None,STOP
        async def generate_vision_query(self,**kwargs):
            return 'synthetic truncated response',LENGTH
        def pop_session_usage(self,*args):return {}
        async def close(self):pass
    async def check():
        cfg=fixture([])[1]['configurable']['agent_config']
        cfg.llm_base_url='http://127.0.0.1:1/v1'
        cfg.llm_model='synthetic-no-api'
        cfg.tools_to_use=[]
        cfg.work_dir=str(tmp_path)
        cfg.mac_variant=variant
        cfg.max_steps=4
        cfg.num_key_frames=1
        cfg.mac_candidate_count=1
        cfg.mac_max_samples=1
        workflow=SpatialAgentWorkflow(cfg)
        await workflow.llm_client.close()
        workflow.llm_client=Synthetic()
        workflow.llm_client.config=cfg
        try:
            result=await workflow.arun(instruction='Which choice?\nA. one\nB. two',
                images=[Image.new('RGB',(32,32),'red')],frame_indices=[10],fps=25,
                total_video_frames=100,duration_sec=4,session_id='smoke')
            assert result['termination_reason']=='completed' and result['step_count']==2
            assert requests[0][0]=='planning' and 'image_url' not in str(requests[0][1])
            proposals=[m for k,m in requests if k=='lanes_anchor']
            assert 'Response Format (MANDATORY)' not in proposals[0][0]['content']
            assert 'Response Format (MANDATORY)' in proposals[0][-1]['content']
            assert 'Pre-execution review' in proposals[1][-2]['content']
            reviews=dict(requests)
            original = next(part for part in proposals[0][1]['content'] if part['type']=='image_url')
            assert reviews['consistency_evaluator'][-1]['content'][1:] == [original]
            assert reviews['evidence_evaluator'][-1]['content'][1:] == [original]
            answer=reviews['sufficiency_evaluator']
            assert 'PRIVATE_PLAN' not in str(answer)
            content=answer[-1]['content']
            assert content[1] == original
            assert 'Correct answer:' not in str(answer)
            assert 'original video frame 10' in content[0]['text']
            record=json.loads(content[0]['text'])['information'][0]
            assert record['call']==action
            if action==SHOW:
                assert record['attachments']==[2] and len(content)==3
                assert content[2]==proposals[1][-3]['content'][-1]
            elif action==TIME:
                assert 'value=0.4' in record['feedback']
            else:
                assert 'finish_reason=length' in record['feedback'] and 'output truncated' in record['feedback']
            events=list(iter_events(tmp_path/'session-smoke/trace.jsonl.gz'))
            assert sum(e['event_type']=='mac_decision' for e in events)==2
            assert 'base64,' not in json.dumps(events)
        finally:
            await workflow._kernel_pool.shutdown_all()
    asyncio.run(check())

@pytest.mark.skipif(os.environ.get('SPATIAL_TEST_KERNEL')!='1',reason='Opt-in Jupyter')
@pytest.mark.parametrize('mode',['react','memory_controller'])
@pytest.mark.parametrize('case',['invalid_then_success','limit','tool_failure','tool_oom','transport','truncated_fresh','kernel_unavailable'])
def test_once_per_step(mode,case,tmp_path,monkeypatch):
    from spatial_agent.workflow import SpatialAgentWorkflow
    from spatial_agent.tools import ToolsModule
    from spatial_agent.mac.notool import FreshAnswerFailed
    monkeypatch.setattr(ToolsModule,'TOOL_NAMES',('Graph','Time','Mask','Geometry','Draw'))
    monkeypatch.setenv('PYTHONPATH',str(Path(__file__).parent)+os.pathsep+os.environ.get('PYTHONPATH',''))
    stages=[]
    prompts=[]
    class Synthetic:
        async def generate(self,messages,**kwargs):
            role=kwargs.get('purpose','native')
            stages.append(role)
            if role=='planning':return 'Inspect.',None,STOP
            if role.endswith('_evaluator'):return json.dumps(grade(1)),None,STOP
            if role in ('native','lanes_anchor','lanes_recovery'):
                from spatial_agent.llm.react_prompt import action_format
                assert messages[-1]['content'].endswith(action_format())
                assert str(messages).count("Response Format (MANDATORY)") == 1
            prompts.append(messages)
            if case=='transport':raise TimeoutError('inference unavailable')
            if case=='tool_oom':
                return raw(TIME if len(prompts)==1 else A),None,STOP
            if case=='tool_failure':
                action=dict(tool='tools.Time.frame_to_seconds',args={'frame_index':'missing_var'})
                return raw(action if len(prompts)==1 else A),None,STOP
            if case=='invalid_then_success' and stages.count('native')+stages.count('lanes_anchor')>1:
                return raw(A),None,STOP
            return 'bad',None,LENGTH
        async def generate_vision_query(self,**kwargs):
            stages.append('fresh')
            assert 'PRIVATE_PLAN' not in kwargs['question']
            return r'\boxed{B}',LENGTH if case=='truncated_fresh' else STOP
        def pop_session_usage(self,*a):return {}
        async def close(self):pass
    async def check():
        cfg=fixture([])[1]['configurable']['agent_config']
        cfg.controller_mode=mode
        cfg.llm_base_url='http://127.0.0.1:1/v1'
        cfg.llm_model='synthetic-no-api'
        cfg.tools_to_use=[]
        cfg.work_dir=str(tmp_path)
        cfg.max_steps=2
        cfg.num_key_frames=1
        cfg.mac_candidate_count=cfg.mac_max_samples=1
        wf=SpatialAgentWorkflow(cfg)
        await wf.llm_client.close()
        wf.llm_client=Synthetic()
        wf.llm_client.config=cfg
        injected=[]
        if case=='tool_oom':
            from spatial_agent.kernel.manager import JupyterKernelManager
            execute=JupyterKernelManager.execute
            async def inject(kernel,code,*args,**kwargs):
                if 'tools.Time.frame_to_seconds(' in code:
                    injected.append(code)
                    code='raise RuntimeError("CUDA out of memory")'
                return await execute(kernel,code,*args,**kwargs)
            monkeypatch.setattr(JupyterKernelManager,'execute',inject)
        if case=='kernel_unavailable':
            from unittest.mock import AsyncMock
            wf._kernel_pool.acquire=AsyncMock(side_effect=RuntimeError('kernel unavailable'))
        try:
            job=wf.arun(instruction='Which choice?\nA. one\nB. two',
                images=[Image.new('RGB',(32,32),'red')],frame_indices=[10],fps=25,
                total_video_frames=100,duration_sec=4,session_id='smoke')
            if case=='truncated_fresh':
                with pytest.raises(FreshAnswerFailed):await job
                assert stages.count('fresh')==1
                return
            result=await job
            if case in ('invalid_then_success','tool_failure','tool_oom'):
                assert result['final_answer']['text']=='A' and 'fresh' not in stages
                assert result['step_count']==2
                expected={'invalid_then_success':'Action failed:', 'tool_failure':'missing_var', 'tool_oom':'CUDA out of memory'}
                assert expected[case] in str(prompts[-1])
                if case=='tool_oom':assert len(injected)==1
            else:
                assert result['final_answer']['text']=='B' and stages.count('fresh')==1
                assert result['step_count']==dict(transport=1,kernel_unavailable=0).get(case,2)
                if case=='kernel_unavailable':wf._kernel_pool.acquire.assert_awaited_once()
                if case=='transport':assert len(prompts)==1
        finally:
            await wf._kernel_pool.shutdown_all()
    asyncio.run(check())
