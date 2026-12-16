"""Render text-only audit copies of native, ordered model requests. No model calls."""
import asyncio
import importlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from spatial_agent.config import SpatialAgentConfig,set_config
from spatial_agent.kernel.feedback_collector import FeedbackCollector
from spatial_agent.kernel_types.input_images import InputImages
from spatial_agent.kernel_types.metadata import Metadata
from spatial_agent.kernel_types.vlm_module import _LOCATE_VERIFY_PREAMBLE
from spatial_agent.llm.frame_mapping import select_key_frame_indices,query_image_label
from spatial_agent.llm.react_prompt import action_format, build_react_system_prompt
from spatial_agent.llm.vision_prompt import get_locate_system_prompt,get_thinking_system_prompt
from spatial_agent.mac.format import format_response
from spatial_agent.nodes.llm_step_node import _state_messages_to_openai
from spatial_agent.nodes.plan_node import plan_node
from spatial_agent.nodes.router import COT_FALLBACK_SYSTEM_PROMPT

ROOT=Path(__file__).resolve().parents[1]
IMAGE=dict(type='image_url')
question='<question>\n\n<benchmark answer instruction>\nA. <option A>\nB. <option B>'
sections=[]


def render(title,messages,description='',schema=None):
    lines=[]
    for msg in messages:
        body=msg['content']
        if isinstance(body,list):
            body='\n'.join(x['text'] if x['type']=='text' else '<image>' for x in body)
        lines.append('['+msg['role']+']\n'+body)
    if schema:
        lines.append('[response_format]\n'+json.dumps(schema,indent=2))
    sections.append((title,description,'\n\n'.join(lines)))


def user(text):
    return dict(role='user',content=text)


class Mock:
    is_running=True
    _init_code='ready'
    async def reset_namespace(self):pass
    def set_injection_code(self,code):pass
    async def execute(self,*args,**kwargs):return SimpleNamespace(error=None)
    async def get_variables(self):return {}
    async def generate(self,messages,**kwargs):
        render('开头规划器',messages,'只收到题目、选项、工具说明及帧元数据。下游收到计划正文。')
        return '<initial plan and CHECKLIST>',None


async def export():
    cfg=SpatialAgentConfig()
    cfg.update_from_dataset_json(str(ROOT/'protocol/dataset.json'))
    cfg.update_from_model_json(str(ROOT/'protocol/model.json'))
    set_config(cfg)
    meta=Metadata(is_video=True,num_images=96,total_frames=960,fps=25,duration_sec=38.4,
                  reconstruct_max_frames=cfg.reconstruct_max_frames)
    pos=select_key_frame_indices(96,32)
    ids=[i*10 for i in pos]
    frames=[Image.new('RGB',(4,4)) for i in range(96)]
    inputs=InputImages(frames,[10*i for i in range(96)])
    mappings=dict(key_frame_indices=ids,key_frame_list_indices=pos,key_frame_video_idx=[0]*32)
    system=build_react_system_prompt(metadata=meta.to_dict(),**mappings)
    env=dict(kernel_manager=Mock(),tools_module=None,feedback_module=None,vlm_module=None,logger=None,
             system_prompt=system,input_images=inputs,metadata_obj=meta,llm_client=Mock(),
             key_frames=[frames[i] for i in pos],agent_config=cfg,**mappings)
    state=dict(session_id='doc',instruction=question,step_count=0,max_steps=cfg.max_steps,
               input_metadata=meta.to_dict())
    config={'configurable':env}
    module=importlib.import_module('spatial_agent.nodes.init_node')
    with patch.object(module,'_build_injection_code',return_value=''):
        initial=await module.init_node(state,config)
    plan=await plan_node(state,config)
    start=_state_messages_to_openai(initial['messages']+plan['messages'])
    render('ReAct · 第一轮',start+[user(action_format())],
           '每轮仅在完整历史末尾附一次格式要求。正常工具动作和提交答案都使用一个 JSON 对象。')
    show=dict(tool='show',args={'image':'InputImages[49]'})
    time=dict(tool='tools.Time.frame_to_seconds',args={'frame_index':490})
    context=start.copy()
    for i,call in enumerate((show,time)):
        variables={} if not i else {'result_1':'result_1: float, value=19.6'}
        step=dict(step_index=i,execution_time_sec=0.12,show_images=[] if i else [{'images':[None]}],
                  new_variables=variables)
        feedback=FeedbackCollector.build_feedback(step,variables,[],structured_tool_call=True)
        if not i:
            feedback+='\n[show() budget] 31/32 images remaining.'
        context.extend([dict(role='assistant',content=format_response(dict(purpose='<purpose>',
                       reasoning='<brief justification>',next_goal='<next goal>',tool_call=call))),
                        user(feedback if i else [dict(type='text',text=feedback),IMAGE])])
    render('ReAct · 带工具反馈的下一轮',context+[user(action_format())],
           '沿用相同计划、关键帧和执行反馈，不插入候选或评价。')
    for title,method,q in [('vlm.locate',get_locate_system_prompt,_LOCATE_VERIFY_PREAMBLE+'<question argument>'),
                            ('vlm.ask_with_thinking',get_thinking_system_prompt,'<question argument>')]:
        render('隔离视觉工具 · '+title,[dict(role='system',content=method()),
               user([dict(type='text',text=query_image_label(inputs[49],1)),IMAGE,dict(type='text',text=q)])])
    render('预算耗尽 · Fresh no-tool',[dict(role='system',content=COT_FALLBACK_SYSTEM_PROMPT),
           user([IMAGE]*32+[dict(type='text',text=question+'\n\nThink step-by-step, then place your final answer inside \\boxed{}.')])])
    return sections


def main():
    entries=asyncio.run(export())
    introduction=(ROOT/'docs/lanes_intro.md').read_text()
    blocks=[]
    for i,(name,note,body) in enumerate(entries,1):
        blocks.append(f'<details>\n<summary>{i:02} · {name}</summary>\n\n{note}\n\n````text\n{body.rstrip()}\n````\n\n</details>')
    (ROOT/'README.md').write_text(introduction.strip()+'\n\n'+'\n\n'.join(blocks)+'\n')


if __name__=='__main__':
    main()
