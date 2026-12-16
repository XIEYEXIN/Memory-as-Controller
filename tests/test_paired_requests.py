"""Exercise inputs at the point of dispatch, independently of model obedience."""
import asyncio
from types import SimpleNamespace
import json
import pytest
from langchain_core.messages import HumanMessage, SystemMessage
from spatial_agent.llm.react_prompt import action_format
from spatial_agent.mac import lanes, lanes_prompts as prompts
from spatial_agent.nodes.llm_step_node import llm_step_node
from test_lanes import fixture, raw, A, SHOW, STOP, IMG, memory


@pytest.mark.parametrize('question,answer,valid', [
    ('Q\nA. red\nB. blue', 'A', True), ('Q\nA. red\nB. blue', 'C', False),
    ('Q\nA. red\nB. blue', 'A. red', False), ('Q\nA. red\nB. blue', 0, False),
    ('Count?',0,True), ('Distance?', 1.25, True), ('Where?', 'on the right', True),
    ('Where?', ' ', False), ('Count?', True, False), ('Count?', None, False),
])
def test_same_action_on_every_turn(question,answer,valid):
    state, config, _, _ = fixture([])
    env=config['configurable']
    env['agent_config'].controller_mode='react'
    state.update(instruction=question,failure_count=0,
                 messages=[SystemMessage(content='tools'),HumanMessage(content=question)])
    reply=raw(dict(tool='ReturnAnswer',args={'answer':answer}))
    seen=[]
    async def generate(messages,**kwargs):
        seen.append(messages)
        return reply,None,STOP
    env['llm_client']=SimpleNamespace(generate=generate)
    for step in range(2):
        state['step_count']=step
        result=asyncio.run(llm_step_node(state,config))
        assert bool(result['current_llm_response']) is valid
        assert seen[-1][-1]==dict(role='user',content=action_format())
        assert str(seen[-1]).count('Response Format (MANDATORY)')==1
        assert 'Response Format (MANDATORY)' not in str(result['messages'])
        state['messages'].extend(result['messages'])
        if valid:
            assert lanes.parse(reply,STOP,step,question)==result['current_llm_response']['tool_call']
        else:
            with pytest.raises(ValueError):
                lanes.parse(reply,STOP,step,question)
    for i in range(6):
        assert action_format().replace('Every response MUST','If proposing an action, you MUST' if i else 'Every response MUST') in prompts.proposal(0,i,[])
    assert prompts.proposal(0,6,[],{'validation':[]}).endswith(action_format())


def test_explicit_options_and_extra_arguments():
    with pytest.raises(ValueError):
        lanes.parse(raw(A),STOP,0,'Select one',['B','C'])
    with pytest.raises(ValueError):
        lanes.parse(raw(dict(tool='ReturnAnswer',args={'answer':'A','reason':'x'})),STOP,0,'Q')


@pytest.mark.parametrize('bench',['videomme','cvbench','vsibench_unbiased','osibench','omni3d'])
def test_review_images_without_examples(bench):
    state,config,_,_=fixture([])
    cfg=config['configurable']['agent_config']
    cfg.benchmark=bench
    access=dict(key_frame_count=2,reference_image_count=1,key_frame_indices=[7,7],
                key_frame_list_indices=[1,2],key_frame_video_idx=[1,2])
    frames=[dict(type='image_url',image_url={'url':name}) for name in ('frame1','frame2')]
    ref=dict(type='image_url',image_url={'url':'reference'})
    original=prompts.initial_frames([HumanMessage(content=[*frames,ref]),HumanMessage(content=[IMG])],access)
    assert original==frames
    record=dict(step=0,call=SHOW,status='success',feedback='TOOL_VALUE',attachments=[IMG],
                observation=memory.observation({},'status\n[Output]\nTOOL_VALUE',1))
    state.update(mac_history=[record])
    evidence_views = []
    for axis,expected,ids in [('consistency',frames,None),('sufficiency',frames+[IMG],[3]),('evidence',frames+[IMG],[3])]:
        candidate=dict(candidate_id='c1',call=A if axis=='sufficiency' else SHOW)
        sys,user=prompts.messages(axis,state,cfg,candidate,access,original)
        assert 'Correct answer:' not in sys['content'] and 'Reference questions' not in sys['content']
        assert user['content'][1:]==expected
        data=json.loads(user['content'][0]['text'])
        assert 'InputImages_2[2]' in data['initial_frame_labels'][1]
        if ids:
            assert data['information'][0]['attachments']==ids
            assert data['remaining_action_rounds']==state['max_steps']-state['step_count']
            assert 'not attached here' not in sys['content']
            data.pop('candidates')
            evidence_views.append((data,user['content'][1:]))
        else:
            assert 'TOOL_VALUE' not in str(data) and 'information' not in data
    assert evidence_views[0]==evidence_views[1]
    with pytest.raises(ValueError):
        prompts.initial_frames([HumanMessage(content=[IMG])],access)
