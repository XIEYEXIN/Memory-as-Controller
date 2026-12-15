"""Planner-only history ablation. No model calls and no modification of the source history."""
import re

from .prompts import REVIEW
from .wire import canonical


GUIDE = """Use the execution record below to track what was actually checked. A previous plan describes an intention. Empty detections leave the target unresolved. A caller-supplied label is not an observation. Use the original and returned images for visual details.
Execution record:"""


def plan(text, tokenizer):
    text = ' '.join((text or '').split())
    match = re.match(r'.+?[.?!](?=\s|$)', text)
    if not match or not re.search('[a-zA-Z]', match[0]):
        return ''
    sentence = match[0]
    if len(tokenizer.encode(sentence, add_special_tokens=False)) > 64:
        return ''
    return 'Previous plan (unverified): ' + sentence


def entry(row, observation):
    call = row['call']
    name, args = call['tool'], call['args']
    label = f"[{row['step']}] {name}"
    if 'image' in args:
        label += ' on ' + str(args['image'])
    elif 'images' in args:
        label += ' on ' + canonical(args['images'])
    if not row['success']:
        return label + ' | failed | see error at this step'
    if name == 'ocr':
        if re.fullmatch(r'(?:Extracted text:\s*)?', observation, re.I):
            return label + ' | OCR | empty | no text returned'
        return label + ' | OCR | text returned'
    generated = re.match(r'Generated (img_\d+):', observation)
    if generated:
        label += ' | pixels | returned ' + generated[1]
        if 'bbox_2d' in args:
            label += ' | box=' + canonical(args['bbox_2d'])
        if name == 'visualize_regions':
            label += ' | caller annotations'
        if name == 'localize_objects' and re.search(r'Regions:\s*\[\]', observation):
            label += ' | no regions returned'
        return label
    return label + (' | result returned' if observation else ' | empty response')


def planner_history(messages, records, tokenizer):
    if not records.history:
        return messages
    result = []
    for msg in messages:
        content = msg['content']
        if msg['role'] == 'user' and isinstance(content, str) and content.startswith(REVIEW):
            continue
        if msg['role'] == 'assistant' and msg.get('tool_calls'):
            msg = dict(msg, content=plan(content, tokenizer))
        result.append(msg)
    observations = {r['step']: r['observation'].strip() for r in records.information}
    lines = [entry(row, observations.get(row['step'], '')) for row in records.history]
    return [*result, dict(role='user', content='\n'.join([GUIDE, *lines]))]
