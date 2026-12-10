"""Content-addressed text traces. Never persist inline image data or tensors."""
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path


def clean(value):
    if isinstance(value, str):
        if value.startswith('data:image/'):
            return {'image_sha256': hashlib.sha256(value.encode()).hexdigest(),
                    'encoding': value.split(';', 1)[0], 'inline_bytes': len(value)}
        return value
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [clean(v) for v in value]
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return {'type': type(value).__name__, 'summary': str(value)[:500]}


def blob(root, value):
    data = json.dumps(clean(value), sort_keys=True, ensure_ascii=False,
                      separators=(',', ':'), allow_nan=False).encode()
    sha = hashlib.sha256(data).hexdigest()
    path = Path(root)/'blobs'/(sha+'.json.gz')
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        temp = path.with_name(path.name+f'.{os.getpid()}.tmp')
        temp.write_bytes(gzip.compress(data))
        temp.replace(path)
    return sha


def event(root, session, data):
    directory = Path(root)/('session-'+str(session))
    directory.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(clean(data), ensure_ascii=False, allow_nan=False).encode()+b'\n'
    with (directory/'trace.jsonl.gz').open('ab') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        handle.write(gzip.compress(payload))


def api_event(config, session, messages, kwargs, response, purpose):
    if not session or not config.enable_logging or not config.compact_traces:
        return
    root = config.work_dir or 'work_dir/spatial_agent'
    body = response.model_dump()
    # Full-context prompt logprobs repeat the entire prefix for every candidate.
    # The decision event retains only actual action-suffix probabilities.
    body.pop('prompt_logprobs', None)
    body.pop('prompt_token_ids', None)
    choice = body['choices'][0]
    event(root, session, dict(event_type='api_call', purpose=purpose,
        messages=[blob(root, m) for m in messages], params=clean(kwargs),
        response=blob(root, body), finish_reason=choice.get('finish_reason'),
        output_empty=not bool((choice['message'].get('content') or '').strip()),
        output_truncated=choice.get('finish_reason')=='length', usage=body.get('usage')))


def iter_events(path):
    path = Path(path)
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rt') as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)
