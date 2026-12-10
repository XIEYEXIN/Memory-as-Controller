"""Keep the native markdown envelope and the original JSON tool call."""
import json


def format_response(response):
    return (f'**Purpose**: {response["purpose"]}\n\n'
            f'**Reasoning**: {response["reasoning"]}\n\n'
            f'**Next Goal**: {response["next_goal"]}\n\n'
            '**Tool Call**:\n```json\n' +
            json.dumps(response['tool_call'], ensure_ascii=False) + '\n```')
