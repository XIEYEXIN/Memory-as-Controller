"""Export the single direct visual request without a model or dataset."""
import asyncio
import json
from pathlib import Path
from spatial_agent.config import SpatialAgentConfig
from spatial_agent.mac.notool import fresh_answer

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


class Capture:
    async def generate_vision_query(self, *, images, question, system_prompt, **kwargs):
        render('Fresh no-tool', [dict(role='system',content=system_prompt),
               user([*images,dict(type='text',text=question)])],
               '图像占位按输入顺序排列。多视频时每张图附视频来源与帧号。')
        return r'\boxed{A}', dict(finish_reason='stop')


async def export():
    cfg=SpatialAgentConfig()
    cfg.update_from_dataset_json(str(ROOT/'protocol/dataset.json'))
    cfg.update_from_model_json(str(ROOT/'protocol/model.json'))
    await fresh_answer(Capture(),cfg,[IMAGE]*cfg.num_key_frames,question,'doc')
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
