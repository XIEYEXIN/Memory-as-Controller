"""Check the English prompt appendix without downloading weights or samples."""
import json
import re
import unittest
from pathlib import Path

import jinja2
from image_mac import fixed, joint_n, prompts, react_json, stop
from image_mac.run import OFFLINE, question
from tool.base_tool import TOOL_REGISTRY

ROOT = Path(__file__).resolve().parents[1]


class PromptAppendix(unittest.TestCase):
    def test_prompt_blocks(self):
        doc = (ROOT/'README.md').read_text()
        blocks = dict(re.findall(r'<summary>(.*?)</summary>\n\n`{4}text\n(.*?)\n`{4}', doc, re.S))
        for key in ('ALTERNATIVES', 'ACTION', 'BASE',
                    'N_VISUAL', 'G_STATUS', 'S_VISUAL', 'FORMAT', 'REVIEW', 'FRESH'):
            self.assertEqual(blocks[key], getattr(prompts, key), key)
        stop_doc = (ROOT/'docs/ablations/v3-stop/README.md').read_text()
        for key,value in [('GAP_REVIEW',stop.RUBRIC),('GAP_FORCE',stop.FORCE),('GAP_OUTPUT',stop.OUTPUT)]:
            self.assertEqual(blocks[key], value)
            self.assertIn(value, stop_doc)
        self.assertNotIn(prompts.S_VISUAL, stop_doc)
        self.assertEqual(blocks['JOINT_N'], joint_n.RUBRIC)
        self.assertEqual(json.loads(blocks['JOINT_N_SCHEMA · 工具 ID 0 和 2']), joint_n.response_format(['0','2']))
        self.assertIn(joint_n.RUBRIC, (ROOT/'docs/ablations/v3-joint-n/README.md').read_text())
        self.assertEqual(blocks['ReAct / output'], react_json.OUTPUT)
        self.assertEqual(blocks['v3-fixed / free'], fixed.FREE)
        self.assertEqual(blocks['v3-fixed / restricted'], fixed.RESTRICTED)
        fixed_doc = (ROOT/'docs/ablations/v3-fixed/README.md').read_text()
        for index, family in fixed.FAMILIES.items():
            self.assertEqual(blocks[f'v3-fixed / {index}'], family.prompt)
            self.assertIn(family.prompt, fixed_doc)
        self.assertEqual(json.loads(blocks['LANES']), list(prompts.LANES))
        self.assertEqual(json.loads(blocks['RESPONSE_FORMAT']), prompts.RESPONSE_FORMAT)
        env = jinja2.Environment(loader=jinja2.FileSystemLoader(ROOT/'template'),
                                 trim_blocks=True, lstrip_blocks=True)
        self.assertEqual(blocks['ReAct / system'], env.get_template('prompt_en.jinja2')
                         .render(has_state_retrieval=False).strip())
        q = question(dict(prompt='{question and choices}', type='multi-choice'))
        self.assertEqual(blocks['No-tool / user'], 'Available images: {image IDs}\n\n'+q+
                         '\n{original image attachments}')
        expected = [dict(type='function', function=dict(name=n,description=TOOL_REGISTRY[n].description,
                        parameters=TOOL_REGISTRY[n].parameters)) for n in OFFLINE]
        self.assertEqual(json.loads(blocks['ReAct / tools']), expected)
        schemas = {item['function']['name']:item['function'] for item in expected}
        for fn in (stop.review_format,stop.tool_format):
            self.assertIn(json.dumps(fn(schemas),ensure_ascii=False,indent=2),stop_doc)
