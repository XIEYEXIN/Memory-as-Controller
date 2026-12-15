import base64
from io import BytesIO
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock

from PIL import Image

from api.vision_utils import build_multimodal_message, image_protocol
from image_mac.run import ImageAgent, MAC_MODES, question
from image_mac.wire import Wire

ROOT = Path(__file__).resolve().parents[1]
MODEL = 'Qwen3.5-9B'
LIMITS = dict(min_pixels=4096,max_pixels=1048576)


def picture(part):
    header,payload = part['image_url']['url'].split(',',1)
    assert header=='data:image/png;base64'
    return Image.open(BytesIO(base64.b64decode(payload)))


class Pixels(unittest.IsolatedAsyncioTestCase):
    def test_launch_and_manifest_match_client(self):
        script=(ROOT/'scripts/serve_image_model.sh').read_text()
        size=json.loads(re.search(r"--mm-processor-kwargs '([^']+)'",script)[1])['size']
        self.assertEqual(size,dict(shortest_edge=4096,longest_edge=1048576))
        cfg=json.loads((ROOT/'protocol/hr100-seed42.json').read_text())
        self.assertEqual(cfg['vision'],image_protocol(MODEL))
        self.assertEqual(cfg['arms'],['notool','react',*MAC_MODES])

    def test_lossless_transport_and_explicit_override(self):
        im=Image.new('RGB',(1024,1024),'white')
        im.putpixel((511,511),(1,2,3))
        images,kw=build_multimodal_message([dict(type='image',image=im)],model_name=MODEL)
        self.assertEqual(kw,LIMITS)
        with picture(images[0]) as output:
            self.assertEqual(output.size,(1024,1024))
            self.assertEqual(output.tobytes(),im.tobytes())
        small,kw=build_multimodal_message([dict(type='image',image=im,max_pixels=100352)],model_name=MODEL)
        self.assertEqual(kw['max_pixels'],100352)
        with picture(small[0]) as output:
            self.assertEqual(output.size,(288,288))

    async def test_original_returned_and_fresh_views(self):
        with tempfile.TemporaryDirectory() as folder:
            src=Path(folder)/'full.png'
            crop=Path(folder)/'crop.png'
            Image.new('RGB',(2048,2048),'red').save(src)
            Image.new('RGB',(768,640),'green').save(crop)
            q=question(dict(type='multi-choice',question='What?',choices=['X','Y']))
            first=dict(role='user',content=[dict(type='image',image=str(src),initial=True),
                                            dict(type='text',text=q)])
            hist=[first,dict(role='assistant',content='Crop.',tool_calls=[dict(id='c',type='function',
                function=dict(name='crop',arguments='{}'))]),
                dict(role='tool',tool_call_id='c',content='Generated img_1: crop'),
                dict(role='user',content=[dict(type='image',image=str(crop)),dict(type='text',text='img_1')])]
            original=None
            for mode in ['notool','react',*MAC_MODES]:
                with self.subTest(mode=mode):
                    a=object.__new__(ImageAgent)
                    a.mode=mode
                    a.model_name=MODEL
                    a.turn=0
                    a.letters='AB'
                    a.selected=[]
                    a.sample='hr:test'
                    a.decode_seed=42
                    a.max_iterations=20
                    a.wire=Mock(generation=AsyncMock(return_value=(dict(content='Answer: A'),'stop')))
                    a.selector=Mock(choose=AsyncMock(return_value=(dict(tool='ReturnAnswer',args=dict(answer='A')),None)))
                    await a._call_llm('System',[first],tools=[])
                    first_view=a.original['content'][0]
                    if original is None:
                        original=first_view
                    self.assertEqual(first_view,original)
                    with picture(first_view) as view:
                        self.assertEqual(view.size,(1024,1024))
                    self.assertEqual(a.wire.mm_kwargs,LIMITS)
                    if mode=='notool':
                        continue
                    await a._call_llm('System',hist,tools=[])
                    messages=(a.wire.generation.await_args.args[0] if mode=='react'
                              else a.selector.choose.await_args.args[1])
                    views=[x for m in messages if isinstance(m.get('content'),list)
                           for x in m['content'] if x['type']=='image_url']
                    self.assertIs(views[0],first_view)
                    with picture(views[1]) as view:
                        self.assertEqual(view.size,(768,640))
                    events=[e.kwargs for e in a.wire.emit.call_args_list if e.args[0]=='image_input']
                    self.assertEqual([e['source'] for e in events],['original','tool'])
                    self.assertNotIn('base64',str(events))
                    await a.fresh_no_tool()
                    self.assertEqual(a.wire.generation.await_args.args[0][1],a.original)
                    self.assertEqual(a.wire.mm_kwargs,LIMITS)

    async def test_tokenization_and_completion_use_same_limits(self):
        wire=object.__new__(Wire)
        wire.mm_kwargs=LIMITS
        wire.model=MODEL
        response=Mock(is_error=False,json=Mock(return_value={}))
        wire.http=Mock(post=AsyncMock(return_value=response))
        for path in ['/tokenize','/v1/chat/completions']:
            await wire.post(path,dict(messages=[dict(role='user',content=[dict(type='image_url')])]))
            self.assertEqual(wire.http.post.await_args.kwargs['json']['mm_processor_kwargs'],LIMITS)
