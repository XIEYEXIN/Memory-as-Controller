"""One JSON action per ReAct turn, translated to MuSE's existing executor."""
import json
import re

import jsonschema

from .controller import ANSWER, parse_action
from .wire import canonical


OUTPUT = """## Response format

Think step-by-step to analyze the question.
Choose exactly one action this turn: call one tool OR submit one answer.
End your response with one JSON object on its own line. Use exactly two fields: "tool" and "args".

1. Call one tool
You may briefly explain what you want to check before the JSON object.
Use one registered tool name and its required arguments. Use only available image IDs.
{"tool":"<tool name>","args":{"<parameter>":"<value>"}}
Use the types in the tool definition. Wait for the result before choosing another action.

2. Submit one answer
When the evidence is sufficient, replace <letter> with one uppercase option letter from the question.
{"tool":"ReturnAnswer","args":{"answer":"<letter>"}}

Do not combine a tool call with an answer. Do not use action lists, XML tags or Markdown fences. Write nothing after the JSON object."""

INVALID = ("The previous action failed validation. No tool was executed and no answer was submitted. "
           "Return exactly one valid JSON action for this turn.")


def planner_messages(messages, tools):
    # Send definitions as text. Passing OpenAI tools would add the competing XML contract.
    system, *history = messages
    registry = '\n'.join(json.dumps(t, ensure_ascii=False) for t in tools)
    intro = '# Tools\n\nYou have access to the following functions:\n\n<tools>\n'
    result = [dict(role='system', content=intro+registry+'\n</tools>\n\n'+system['content'].strip())]
    for msg in history:
        if msg['role'] == 'assistant' and msg.get('tool_calls'):
            call, = msg['tool_calls']
            fn = call['function']
            args = fn['arguments']
            action = dict(tool=fn['name'], args=json.loads(args) if isinstance(args,str) else args)
            text = (msg.get('content') or '').strip()
            result.append(dict(role='assistant',content=(text+'\n' if text else '')+json.dumps(action,ensure_ascii=False,separators=(',',':'))))
        else:
            result.append(msg)
    result.append(dict(role='user',content=OUTPUT))
    return result


def unique_fields(items):
    fields = dict(items)
    if len(fields) != len(items):
        raise ValueError('Repeated JSON field')
    return fields


def parse_reply(message, tools, letters, step):
    if message.get('tool_calls'):
        raise ValueError('Unexpected native tool call')
    text = (message.get('content') or '').strip()
    reason, _, line = text.rpartition('\n')
    if re.search(r'[{}]|<tool_call>|<function=|\x60{3}|^\s*Answer:',reason,re.M | re.I):
        raise ValueError('Multiple actions or incompatible format')
    # Never extract just the first/last valid call from a mixed or duplicated response.
    obj = json.loads(line, object_pairs_hook=unique_fields)
    schemas = {t['function']['name']:t['function'] for t in tools}
    try:
        action = parse_action(canonical(obj), schemas, letters, dispatch=True)
    except jsonschema.ValidationError as exc:
        raise ValueError('Arguments do not match the tool contract') from exc
    name, args = action['tool'], action['args']
    if name == ANSWER:
        if not isinstance(args['answer'],str) or not re.fullmatch('[A-Z]',args['answer']):
            raise ValueError('Expected one uppercase option letter')
        return dict(answer='Answer: '+args['answer'], tool_calls=[])
    if set(args) - set(schemas[name]['parameters']['properties']):
        raise ValueError('Unexpected tool argument')
    fn = dict(name=name,arguments=canonical(args))
    return dict(answer=reason.strip(),tool_calls=[dict(id=f'call_{step}_0',type='function',function=fn)])
