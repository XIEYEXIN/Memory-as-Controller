"""Build separate evidence and execution views for one v3-lanes decision."""
from dataclasses import dataclass, field
import re

from . import prompts
from .wire import canonical


def execution_status(result):
    """Keep status metadata only. A successful empty detection is still a completed call."""
    if isinstance(result, dict):
        status = {k: result[k] for k in ('error', 'warning', 'warnings') if result.get(k)}
        status['success'] = not status.get('error') and result.get('success') is not False
        return status
    if isinstance(result, str) and result.lower().startswith(
        ('error', 'failed', 'an error occurred when calling tool', 'tool ')):
        return dict(success=False, error=result)
    return dict(success=True)


@dataclass
class ReviewHistory:
    history: list = field(default_factory=list)
    information: list = field(default_factory=list)
    images: list = field(default_factory=list)
    originals: list = field(default_factory=list)
    available_image_ids: list = field(default_factory=list)
    system_feedback: list = field(default_factory=list)

    def _content(self, state, images):
        text = canonical(dict(state, original_image_count=len(self.originals)))
        return [*images, dict(type='text', text='\n'+text)] if images else text

    def diagnostic_content(self, state):
        return self._content(state, self.originals)

    def evidence_content(self, state):
        # History indexes returned images from 1. Shift a copy for this request only.
        info = [dict(row, attachments=[i + len(self.originals) for i in row['attachments']])
                if 'attachments' in row else row for row in self.information]
        return self._content(dict(state, information=info), [*self.originals, *self.images])


def project(records, messages, statuses):
    """Only images following a completed tool response belong to that call."""
    view = ReviewHistory()
    if statuses and len(statuses) != len(records):
        raise ValueError('Tool execution statuses out of sync with completed calls')
    attachments = {}
    current = None
    for i, msg in enumerate(messages):
        role, content = msg['role'], msg['content']
        if role == 'tool':
            current = msg['tool_call_id']
            continue
        if role == 'user' and isinstance(content, list):
            images = [item for item in content if item['type'] in ('image_url','image')]
            if current is not None:
                attachments.setdefault(current, []).extend(images)
            elif i == 1:
                view.originals = images
                view.available_image_ids.extend(f'img_{j}' for j in range(len(images)))
        elif i > 1 and (role == 'system' or role == 'user' and isinstance(content, str)
                        and not content.startswith(prompts.REVIEW)):
            view.system_feedback.append(content)
        current = None

    for i, (call_id, row) in enumerate(records):
        text = row['observation']
        returned = attachments.get(call_id, [])
        status = statuses[i] if statuses else execution_status(text)
        step = {key:row[key] for key in ('step','group','call')}
        view.history.append(dict(step, **status))
        if not status['success']:
            continue
        record = dict(step, success=True, observation=text)
        if returned:
            start = len(view.images) + 1
            view.images.extend(returned)
            record['attachments'] = list(range(start,start+len(returned)))
            match = re.match(r'Generated (img_\d+):',text)
            if match:
                view.available_image_ids.append(match[1])
        view.information.append(record)
    return view
