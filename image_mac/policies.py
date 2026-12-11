"""Independent proposal, review and decision switches for the v3 comparison."""
import math
from statistics import mean

PROPOSALS = ('native', 'lanes', 'batch')
REVIEWS = ('original', 'grounded')
DECISIONS = ('linear', 'anchor', 'weighted', 'geometric', 'typecenter')

def decision(calls, base, grades, policy):
    if policy not in DECISIONS:
        raise ValueError(policy)
    if policy == 'typecenter':
        is_answer = [call['tool'] == 'ReturnAnswer' for call in calls]
        if any(is_answer) and not all(is_answer):
            peaks = {kind: max(z for z, flag in zip(base, is_answer) if flag == kind) for kind in (True, False)}
            base = [z - peaks[kind] for z, kind in zip(base, is_answer)]
    scores = []
    for z, row in zip(base, grades):
        axes = {k: v['score'] for k, v in row.items() if v is not None}
        f = mean(axes.values()) if axes else 0.
        if policy == 'weighted' and 'evidence' in axes and 'consistency' in axes:
            f = 0.7 * axes['evidence'] + 0.3 * axes['consistency']
        if policy == 'geometric' and axes:
            # Map -1,0,+1 to .1,.5,.9 before combining; invert after the mean.
            f = (math.exp(mean(math.log(.5 + .4*s) for s in axes.values())) - .5) / .4
        scores.append(z + 2*f)
    selected = max(range(len(scores)), key=scores.__getitem__) if scores else None
    if policy == 'anchor' and calls and all(c['tool'] == 'ReturnAnswer' for c in calls):
        # Use first proposal only on a real, observed S tie. Missing reviews cannot create a tie.
        first = grades[0].get('sufficiency')
        winner = grades[selected].get('sufficiency')
        if first and winner and first['score'] == winner['score']:
            selected = 0
    return scores, selected

def batch_schema(schemas, letters, remaining):
    def action(name, args):
        return {'type':'object','properties':{'tool':{'type':'string','enum':[name]},'args':args},
                'required':['tool','args'],'additionalProperties':False}
    tools = [action(name, schema['parameters']) for name,schema in schemas.items()]
    answer = action('ReturnAnswer', {'type':'object','properties':{'answer':{'type':'string','enum':list(letters)}},
                                      'required':['answer'],'additionalProperties':False})
    group = action('ToolGroup', {'type':'object','properties':{'calls':{'type':'array','minItems':2,
                   'maxItems':max(2,remaining),'items':{'anyOf':tools}}},'required':['calls'],'additionalProperties':False})
    options = [*tools, answer]
    if remaining >= 2:
        options.append(group)
    return {'type':'json_schema','json_schema':{'name':'next_actions','strict':True,'schema':{
        'type':'object','properties':{'actions':{'type':'array','maxItems':4,'items':{'anyOf':options}}},
        'required':['actions'],'additionalProperties':False}}}
