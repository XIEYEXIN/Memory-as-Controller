"""Build a Qwen3.5 template with opt-in muse_schema_last and render offline examples."""
import argparse
import json
from pathlib import Path

import jinja2

from image_mac.run import OFFLINE, REACT_FAILURE, question
from image_mac.ordered import build_template, ordered_context
from image_mac.react_json import planner_messages, INVALID
from tool.base_tool import TOOL_REGISTRY


def examples():
    root = Path(__file__).resolve().parents[1]
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(root / 'template'))
    system = env.get_template('prompt_en.jinja2').render(has_state_retrieval=False)
    tools = [dict(type='function', function=dict(name=n, description=TOOL_REGISTRY[n].description,
                                                parameters=TOOL_REGISTRY[n].parameters)) for n in OFFLINE]
    task = question(dict(type='multi-choice', question='Which word is printed on the panel?',
                         choices=['OPEN', 'EXIT', 'HELP', 'STOP']))
    def image_turn(text):
        return dict(role='user', content=[dict(type='image'), dict(type='text', text='\n' + text)])
    initial = [dict(role='system', content=system), image_turn('Available images: img_0\n\n'+task)]
    def call(i, text, name, args):
        fn = dict(name=name, arguments=args)
        return dict(role='assistant', content=text, tool_calls=[dict(type='function', id=i, function=fn)])
    desc = 'Cropped img_0 at bbox_2d [0.2, 0.2, 0.6, 0.7]'
    history = [
        call('a', 'I will read the text on the original image.', 'ocr', {'image':'img_0'}),
        dict(role='tool', tool_call_id='a', content='Extracted text: '),
        call('b', 'I will isolate the panel to inspect its lettering.', 'crop',
             {'image':'img_0','bbox_2d':[0.2, 0.2, 0.6, 0.7]}),
        dict(role='tool', tool_call_id='b', content='Generated img_1: '+desc),
        image_turn('img_1: '+desc),
    ]
    return tools, {'first': initial, 'history': initial+history,
                   'after-length': initial+history+[dict(role='user',content=REACT_FAILURE)]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('chat_template', type=Path)
    cli.add_argument('out', type=Path)
    args = cli.parse_args()
    source = build_template(args.chat_template.read_text())
    env = jinja2.Environment(trim_blocks=True, lstrip_blocks=True)
    env.filters['tojson'] = lambda x: json.dumps(x, ensure_ascii=False)
    template = env.from_string(source)
    tools, turns = examples()
    args.out.mkdir(exist_ok=True, parents=True)
    (args.out / 'react.jinja').write_text(source)
    turns['after-invalid'] = turns['history'] + [dict(role='user',content=INVALID)]
    for name, messages in turns.items():
        messages = planner_messages(ordered_context(messages), tools)
        rendered = template.render(messages=messages, tools=None,
                                   add_generation_prompt=True, enable_thinking=False)
        (args.out / (name+'.txt')).write_text(rendered)


if __name__ == '__main__':
    main()
