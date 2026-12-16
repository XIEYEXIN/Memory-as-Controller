"""Fixed tool families for proposal attempts; only the Planner emits actions."""
from . import lanes_prompts as p

FAMILIES = {
    1: (('vlm.locate', 'tools.SAM3.'),
        'Localization and segmentation. Locate or re-identify the target in a suitable frame, or segment it with SAM3.'),
    2: (('show', 'tools.Draw.', 'tools.Graph.'),
        'Inspect a view. Show a relevant frame, existing result, or useful overlay or plot. Drawing alone adds no new observation.'),
    4: (('tools.Reconstruct.', 'tools.Geometry.', 'tools.Mask.', 'tools.Time.'),
        'Reconstruction and measurement. Establish geometry, measure a mask, or convert a time or frame reference using existing inputs.'),
    5: (('vlm.ask_with_thinking',),
        'Visual reading and comparison. Ask the visual model to verify a specific unresolved detail across one or more actual views.'),
}
FREE = """Propose one different next action. Seek a missing observation, or submit a defensible answer if evidence suffices.
Earlier proposals have not run. Do not use their anticipated results or variables."""


def matches(index, name):
    return any(name.startswith(key) if key.endswith('.') else name == key for key in FAMILIES[index][0])


def covered(index, pool):
    return index in FAMILIES and any(matches(index, x['call']['tool']) for x in pool)


def proposal(step, index, calls, repair=None):
    if not index or repair is not None:
        return p.proposal(step, index, calls, repair)
    hint = FREE
    form = p.response_format().replace('Your chain-of-thought', 'Brief justification for this action')
    if index in FAMILIES:
        allowed, direction = FAMILIES[index]
        hint = (direction+'\nAllowed tool names or module prefixes: '+', '.join(allowed)+
                '\nUse only one tool from this family. Do not submit an answer. Earlier proposals have not run.'
                ' If this family adds no useful evidence, decline this attempt.')
        form = form.replace(', or `ReturnAnswer`', '')
    return '\n\n'.join([f'Action round {step+1} (kernel step {step}).','## Alternative candidate',hint,
                        'Unexecuted candidates for this turn:\n'+p.canonical(calls),
                        form.replace('Every response MUST','If proposing an action, you MUST'),
                        'If no useful alternative is available, output only NO_ALTERNATIVE.'])
