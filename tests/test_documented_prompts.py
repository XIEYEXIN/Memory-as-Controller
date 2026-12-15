"""Check the English prompt appendix without downloading weights or samples."""
import json
import re
import unittest
from pathlib import Path

import jinja2
from image_mac import prompts
from image_mac.run import OFFLINE, question
from tool.base_tool import TOOL_REGISTRY

ROOT = Path(__file__).resolve().parents[1]


class PromptAppendix(unittest.TestCase):
    def test_prompt_blocks(self):
        doc = (ROOT/'README.md').read_text()
        blocks = dict(re.findall(r'<summary>(.*?)</summary>\n\n`{4}text\n(.*?)\n`{4}', doc, re.S))
        for key in ('EARLY', 'DIVERSITY', 'ALTERNATIVES', 'ACTION', 'BASE', 'N', 'G',
                    'S_BASIC', 'N_VISUAL', 'G_STATUS', 'S_VISUAL', 'FORMAT', 'REVIEW', 'NATIVE_RECOVER', 'FRESH'):
            self.assertEqual(blocks[key], getattr(prompts, key), key)
        self.assertEqual(json.loads(blocks['LANES']), list(prompts.LANES))
        self.assertEqual(json.loads(blocks['RESPONSE_FORMAT']), prompts.RESPONSE_FORMAT)
        env = jinja2.Environment(loader=jinja2.FileSystemLoader(ROOT/'template'),
                                 trim_blocks=True, lstrip_blocks=True)
        self.assertEqual(blocks['ReAct / system'], env.get_template('prompt_en.jinja2')
                         .render(has_state_retrieval=False).strip())
        q = question(dict(prompt='{question and choices}', type='multi-choice'))
        self.assertEqual(blocks['ReAct / user'], 'Available images: {image IDs}\n\n'+q+
                         '\n{original image attachments}')
        expected = [dict(type='function', function=dict(name=n,description=TOOL_REGISTRY[n].description,
                        parameters=TOOL_REGISTRY[n].parameters)) for n in OFFLINE]
        self.assertEqual(json.loads(blocks['ReAct / tools']), expected)
