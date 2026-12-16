"""MuSE prompts with the response contract after the complete execution history."""
from runner.task_instructions import get_task_instruction
from . import fixed, prompts as p
from .wire import canonical


OUTPUT = """## Response format

Think step-by-step to analyze the question. Choose one response for this turn.

1. Use tools
You may briefly state what you want to check before the first call.
Call exactly one function in one tool block. Wait for its result before calling another tool. Use a registered function name, include all required parameters, and use only available image IDs.

<tool_call>
<function=FUNCTION_NAME>
<parameter=PARAMETER_NAME>
PARAMETER_VALUE
</parameter>
</function>
</tool_call>

Repeat the parameter block for each argument. Do not include a second call, a final answer or any text after the tool block.

2. Give the final answer
When you have enough evidence, do not call a tool. Provide your final answer in this EXACT format on a new line:
Answer: [single capital letter]

Do not include any text after the answer."""


def build_template(source):
    """Suppress only Qwen's automatic XML preamble on ordered tool requests."""
    instruction = next((line for line in source.splitlines()
                        if 'If you choose to call a function ONLY reply' in line), None)
    if not instruction or source.count(instruction) != 1 or 'muse_schema_last' in source:
        raise ValueError('Expected the unmodified Qwen3.5 chat template')
    return source.replace(instruction, "{%- if not (muse_schema_last | default(false)) %}\n"
                          + instruction + "\n{%- endif %}")


def without_format(text):
    suffix = '\n\n' + get_task_instruction('multi-choice')
    if not text.endswith(suffix):
        raise ValueError('Expected the MuSE multiple-choice format instruction')
    return text[:-len(suffix)]


def ordered_context(messages):
    """Only change the original user question. The raw history stays intact for fresh fallback."""
    system, original, *history = messages
    if system['role'] != 'system' or original['role'] != 'user':
        raise ValueError('Expected a system message and initial question')
    content = original['content']
    if isinstance(content, str):
        content = without_format(content)
    else:
        content = list(content)
        i, = [idx for idx, part in enumerate(content) if part.get('type') == 'text']
        content[i] = dict(content[i], text=without_format(content[i]['text']))
    return [system, dict(original, content=content), *history]


def lane_request(step, attempt, calls, recovery=None, *, fixed_directions=False):
    """One independent request, including the current pool only on supplement or repair."""
    family = fixed.FAMILIES.get(attempt) if fixed_directions and recovery is None else None
    parts = [f'Action round {step+1}.']
    if recovery is not None:
        parts += [
            '## Revise the next action',
            'The previous proposals were not executed. Review the validation errors and the '
            'evaluations and suggestions below. They may be mistaken. Each grade refers to the '
            'proposal at the same position. Use only the question, images and actual tool results as evidence.',
            canonical(recovery),
            'Give one valid next action. Address the reported issue if it applies. '
            'Do not return a list or NO_ALTERNATIVE.',
        ]
    elif attempt:
        parts.append('## Alternative candidate')
        if family:
            parts.extend([fixed.RESTRICTED, family.prompt])
        elif fixed_directions:
            parts.append(fixed.FREE)
        else:
            parts.extend([p.ALTERNATIVES, p.LANES[attempt-1]])
        parts.append('Unexecuted candidates for this turn:\n'+canonical(calls))
    else:
        parts += ['## First candidate', 'Propose one next action for this question.']
    form = OUTPUT.replace('Choose one response for this turn.',
                          'Return one candidate: a single tool call or a single answer.')
    if attempt and recovery is None:
        number = 3
        if family:
            form = form.split('\n\n2. Give the final answer')[0].replace(
                'a single tool call or a single answer.', 'a single tool call.')
            number = 2
        form += f'\n\n{number}. Decline this approach\nIf this approach adds no useful alternative, output only:\nNO_ALTERNATIVE'
    parts.append(form)
    return '\n\n'.join(parts)
