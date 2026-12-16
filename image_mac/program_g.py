"""Deterministic checks on parsed MuSE tool groups. Never execute a proposal here."""
import ast
import re

_TRANSIENT = re.compile(
    r'\b(?:timed? out|timeout|connection (?:reset|aborted|refused)|temporarily unavailable|'
    r'service unavailable|rate limit(?:ed)?|too many requests|bad gateway|gateway timeout|'
    r'http[ /:]*(?:429|502|503|504))\b', re.I)


def _box(box):
    left, top, right, bottom = box
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        raise ValueError('bbox_2d must satisfy 0 <= left < right <= 1 and 0 <= top < bottom <= 1')


def _check_arguments(name, args, available):
    # native_action already validated names, required fields, types, array lengths,
    # enum values, zoom factor, and remaining budget against the active schemas.
    refs = [args['image']] if 'image' in args else []
    for key in ('images', 'other_images'):
        refs.extend(args.get(key, []))
    for ref in refs:
        if ref not in available:
            raise ValueError(f'unavailable image ID {ref}')
    if 'bbox_2d' in args:
        _box(args['bbox_2d'])
    for key in ('objects', 'images', 'other_images', 'texts'):
        if key in args and not args[key]:
            raise ValueError(f'{key} must be nonempty')
    if name == 'visualize_regions':
        for region in args['regions']:
            _box(region['bbox_2d'])
    if name == 'calculator':
        expr = args['expression'].strip()
        if not re.fullmatch(r'[\d\s+*/().-]+', expr):
            raise ValueError('unsupported calculator characters')
        try:
            ast.parse(expr, mode='eval')
        except (SyntaxError, RecursionError) as exc:
            raise ValueError('invalid calculator syntax') from exc


def validate(action, view, schemas):
    """Candidate filter only. A selected recovery goes through normal execution."""
    if action['tool'] == 'ReturnAnswer':
        return
    calls = action['args']['calls'] if action['tool'] == 'ToolGroup' else [action]
    for pos, call in enumerate(calls):
        name = call['tool']
        try:
            extra = call['args'].keys() - schemas[name]['parameters']['properties'].keys()
            if extra:
                raise ValueError(f'unknown arguments {sorted(extra)}')
            _check_arguments(name, call['args'], view.available_image_ids)
            if call in calls[:pos]:
                raise ValueError('identical call repeated in this group')
            matches = [row for row in view.history if row['call'] == call]
            if matches:
                last = matches[-1]
                retry = (len(matches) == 1 and not last['success']
                         and last['group'] == view.history[-1]['group']
                         and _TRANSIENT.search(str(last.get('error', ''))))
                if not retry:
                    raise ValueError(f'identical to executed step {last["step"]}')
        except ValueError as exc:
            raise ValueError(f'Program G: call {pos+1} ({name}): {exc}') from exc
