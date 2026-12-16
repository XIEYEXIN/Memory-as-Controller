"""Spatial native proposals, review views and wire contracts for v3-lanes."""
import json
import re

from spatial_agent.llm.react_prompt import response_format
from . import evaluators
from .lanes_examples import EXAMPLES
from .memory import metadata_view

LANES = (
    "Find an executable check that could correct a mistaken target or reveal a missing observation.",
    "Try a different frame, source region, measurement, or reading operation that would resolve a different uncertainty.",
    "Consider whether the original frames or returned observations already support a final answer. Submit only a defensible answer. Otherwise seek another observation.",
    "Try an independent way to check the most consequential visual claim.",
    "Use the feedback to propose a useful route still absent from the pool.",
)

ALTERNATIVES = """Propose a different next action for the SAME state. Earlier proposals are unexecuted and create no variables or observations. Changing only wording, a display label or an answer is insufficient."""
REVIEW = """Pre-execution review of the selected tool action. It may be mistaken and supplies no new observation or tool output."""
REVISE = """The previous proposals were not executed. Review the validation errors, evaluations and suggestions below. They may be mistaken. Match grades to candidate IDs. Use only the question, images and actual tool results as evidence."""
N = """Score the expected evidence gain of this proposed tool action for the question. Read its arguments and the successful observations in information. The candidate has not run.
+1: The action can reveal a needed detail or produce an input for a useful next step. Examples include locating a target for segmentation, inspecting a missing event boundary, or reconstructing the frames needed for a measurement.
0: The action rechecks a detail without a clear gain. An overlapping frame or region can still help if the previous observation missed the target.
-1: The action repeats a resolved check without adding information, examines an unrelated region or interval, or produces an intermediate result the remaining budget cannot use.
Distinguish an input from an observation. A requested label, a variable type or a planned computation does not establish the result."""
G = """Check whether this action can execute under its SpatialClaw tool contract and whether it exactly repeats an executed call. Apply the first matching rule.
-1: The function or a required field is missing, an argument violates its type or coordinate contract, an index is out of bounds, or a referenced variable is known to be unavailable or rolled back. Identify the field.
-1: prior_identical_steps contains an executed match. Cite its step. The same function with a different frame, box, query or argument list is a distinct call.
0: A necessary input cannot be verified from the record. Identify what is uncertain.
+1: The call meets its contract and has no exact match. Expected gain and contents of unseen pixels are outside this axis.
History contains executed calls, status and system diagnostics. Check available_variables for names and types. Tool result values, answers and pixels are withheld. Their absence is not an execution failure."""
S = """Judge whether the available observations are sufficient to return the submitted answer to this question.
+1: The available observations support the submitted answer.
0: Sufficiency remains uncertain. The main agent may have seen detail unavailable to you.
-1: The submitted answer lacks necessary support or conflicts with the observations."""
VISUAL = """The information array contains successful calls and their delivered feedback in execution order. Attachment numbers start at 1 in this request. Inspect the returned images with their source calls and text. Initial key frames and reference images are visible to the main agent but are not separately attached here. A visual query returns a description or location, not its input pixels. Empty detections do not establish absence. Caller-supplied labels are not independent evidence. Check frame provenance and any empty or truncated output before relying on an observation."""
CONTRACT = """One structured action has tool and args. InputImages[i] uses a sampled-list position. frame_index refers to the original frame. For multiple videos use InputImages_N and the corresponding video metadata. Distinguish seconds from frame numbers and normalized 0-1000 locations from pixels.
Arguments may reference existing result_N variables, attributes, indices, slices, containers and a supported bound method per leaf. Free calls, operators and nested calls are not allowed. A step cannot use another proposal's future result.
show takes one image or list argument (image, images or visual_input) and an optional label. vlm.locate and vlm.ask_with_thinking take visual_input and question. Their input limits are 8 and 64 images respectively. Excess input can be truncated."""
FORMAT = (
    "Return exactly score, evaluation, and suggestion as JSON. Score this one candidate on your axis. "
    "Give the decisive assessment in evaluation and one actionable next step in suggestion. "
    "Write each text field as one concise English sentence ending with a period, "
    "at most 18 words and 140 characters. Base advice on the current state. Never predict a tool result."
)
TEXT = {"type": "string", "minLength": 1, "maxLength": 140}
SCHEMA = {"type": "json_schema", "json_schema": {"name": "action_review", "strict": True,
    "schema": {"type": "object", "additionalProperties": False,
               "required": ["score", "evaluation", "suggestion"],
               "properties": {"score": {"type": "integer", "enum": [-1, 0, 1]},
                              "evaluation": TEXT, "suggestion": TEXT}}}}


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=False)


def proposal(step, attempt, calls, repair=None):
    parts = [f"Action round {step+1} (kernel step {step})."]
    form = response_format().replace('Your chain-of-thought', 'Brief justification for this action')
    if repair is not None:
        parts.extend(["## Revise the next action", REVISE, canonical(repair),
                      "Give one valid next action. Address the reported issue if it applies. Do not return a list or NO_ALTERNATIVE."])
    elif attempt:
        parts.extend(["## Alternative candidate", ALTERNATIVES, LANES[attempt-1],
                      "Unexecuted candidates for this turn:\n" + canonical(calls)])
        form = form.replace("Every response MUST", "If proposing an action, you MUST")
        form += "\n\nException to the action format: if this approach adds no useful alternative, output only:\nNO_ALTERNATIVE"
    else:
        parts.extend(["## First candidate", "Propose one next action for this question."])
    return "\n\n".join(parts + [form])


def parse_grade(raw):
    row = json.loads(raw)
    if (not isinstance(row, dict) or set(row) != {'score','evaluation','suggestion'}
            or type(row['score']) is not int or row['score'] not in (-1,0,1)):
        raise ValueError('Invalid review fields or score')
    for field in ('evaluation', 'suggestion'):
        s = row[field]
        if (not isinstance(s, str) or len(s) > 140 or len(s.split()) > 18 or not s.endswith('.')
                or not re.search('[A-Za-z]', s) or re.search(r'\n|[!?。！？]|\.\s+\S', s)):
            raise ValueError('Invalid review sentence: '+field)
    return row


def diagnostic(record):
    obs = record['observation']
    fields = ('query_type','num_images','requested_num_images','input_truncated',
              'output_empty','output_truncated','finish_reason','error')
    return dict(step=record['step'], call=record['call'], status=record['status'],
                system_feedback=obs['system_feedback'], warnings=obs['warnings'],
                error=obs['error'], displayed_image_count=obs['displayed_image_count'],
                query_status=[{key:q.get(key) for key in fields} for q in obs['queries']])


def messages(axis, state, cfg, candidate, access):
    call = candidate['call']
    payload = dict(question=state['instruction'], metadata=metadata_view(state['input_metadata']),
                   initial_visual_access=access, candidates=[dict(candidate_id=candidate['candidate_id'], call=call)])
    history = state.get('mac_history', [])
    if axis == 'consistency':
        if state.get('action_errors'):
            payload['system_feedback']=state['action_errors']
        payload.update(history=[diagnostic(r) for r in history],
                       prior_identical_steps=[r['step'] for r in history if r['call']==call],
                       available_variables={k:v.get('type','?') for k,v in state.get('variable_registry',{}).items()})
        # The native VLM section also contains strategy advice for the Planner.
        # Keep only the execution contract here.
        contracts = [call] if call['tool'].startswith('tools.') else [dict(tool='show', args=call['args'])]
        docs = evaluators.tool_docs(contracts, cfg, state['input_metadata']).removeprefix(evaluators.CONTRACT)
        rubric = G + '\nTool contract:\n' + CONTRACT + ('\n'+docs if docs else '')
        content = canonical(payload)
    else:
        if axis == 'evidence':
            rubric = N + '\n' + VISUAL
            payload['remaining_action_rounds'] = state['max_steps'] - state['step_count']
        elif axis == 'sufficiency':
            rubric = S + '\n' + VISUAL
            # Exclude identical stems too, including common questions shared by multiple scenes.
            refs = [r for r in EXAMPLES.get(cfg.benchmark, '').split('\n\n')
                    if r and r.splitlines()[0].casefold() not in state['instruction'].casefold()]
            if refs:
                rubric += '\nReference questions and correct answers from other videos illustrate the answer format. Judge this candidate using only its own evidence.\n\n' + '\n\n'.join(refs)
        else:
            raise ValueError(axis)
        info, images = [], []
        for r in history:
            if r['status'] != 'success':
                continue
            parts = r['attachments']
            first = len(images)+1
            info.append(dict(step=r['step'], call=r['call'], feedback=r['feedback'],
                             query_sources=[q.get('image_sources',[]) for q in r['observation']['queries']],
                             attachments=list(range(first, first+len(parts)))))
            images.extend(parts)
        payload['information'] = info
        content = [dict(type='text',text=canonical(payload)), *images]
    return [dict(role='system',content=rubric+'\n'+FORMAT), dict(role='user',content=content)]
