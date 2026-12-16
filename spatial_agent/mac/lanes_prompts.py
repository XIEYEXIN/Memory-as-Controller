"""Spatial native proposals, review views and wire contracts for v3-lanes."""
import json
import re

from spatial_agent.llm.react_prompt import action_format
from . import evaluators
from spatial_agent.llm.frame_mapping import key_frame_labels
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
+1: The call meets its contract and has no exact match. Use the initial frames and their labels only to check sources and argument constraints. Do not score expected gain or visual agreement with an answer.
History contains executed calls, status and system diagnostics. Check available_variables for names and types. Tool result values, returned images and tool answers are withheld. Their absence is not an execution failure."""
S = """Judge whether the available observations are sufficient to return the submitted answer to this question.
+1: The available observations support the submitted answer.
0: The available evidence leaves the answer uncertain.
-1: The submitted answer lacks necessary support or conflicts with the observations."""
VISUAL = """The information array contains successful calls and their delivered feedback in execution order. Attachment numbers start at 1 in this request. Inspect the returned images with their source calls and text. A visual query returns a description or location, not its input pixels. Empty detections do not establish absence. Caller-supplied labels are not independent evidence. Check frame provenance and any empty or truncated output before relying on an observation."""
INITIAL = """Initial key frames appear first, in initial_frame_labels order. Count attachments from 1 across the entire request. A frame label identifies its source, sampled-list index and original frame number. Separate reference images are not attached as initial key frames."""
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
    form = action_format()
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


def initial_frames(messages, access):
    """Reuse only the first user turn's key-frame attachments, before any RefImages."""
    count = access['key_frame_count']
    if not count:
        return []
    for msg in messages:
        if getattr(msg, 'type', None) == 'human':
            content = msg.content
        elif isinstance(msg, dict) and msg.get('role') == 'user':
            content = msg['content']
        else:
            continue
        parts = [part for part in content if isinstance(part, dict)
                 and part.get('type') == 'image_url'] if isinstance(content, list) else []
        if len(parts) != count + access['reference_image_count']:
            raise ValueError('Initial image count disagrees with the displayed frame and reference counts')
        return parts[:count]
    raise ValueError('Initial user turn missing for visual review')


def messages(axis, state, cfg, candidate, access, initial=()):
    call = candidate['call']
    payload = dict(question=state['instruction'], metadata=metadata_view(state['input_metadata']),
                   initial_visual_access=access, candidates=[dict(candidate_id=candidate['candidate_id'], call=call)])
    history = state.get('mac_history', [])
    images = []
    if axis in ('consistency', 'sufficiency'):
        labels = key_frame_labels(access.get('key_frame_indices'),
                                  access.get('key_frame_list_indices'), access.get('key_frame_video_idx'))
        if len(labels) != len(initial) or len(initial) != access.get('key_frame_count', 0):
            raise ValueError('Every initial review image needs a matching frame label')
        payload['initial_frame_labels'] = labels
        images.extend(initial)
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
        rubric = G + '\n' + INITIAL + '\nTool contract:\n' + CONTRACT + ('\n'+docs if docs else '')
    else:
        if axis == 'evidence':
            rubric = N + '\n' + VISUAL + '\nInitial frames and reference images are visible to the main agent but not attached here.'
            payload['remaining_action_rounds'] = state['max_steps'] - state['step_count']
        elif axis == 'sufficiency':
            rubric = S + '\n' + INITIAL + '\n' + VISUAL
            rubric += '\nJudge the answer using both initial frames and successful tool feedback. Seeing the same image twice is not independent confirmation.'
        else:
            raise ValueError(axis)
        info = []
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
