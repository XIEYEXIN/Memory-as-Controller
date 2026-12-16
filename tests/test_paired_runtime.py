"""Regressions for paired evaluation, without a GPU or benchmark data."""
import asyncio
from types import SimpleNamespace

import pytest
from PIL import Image

from spatial_agent.evals.omni3d import Omni3DBench
from spatial_agent.kernel_types.vlm_module import VLMModule
from spatial_agent.llm.react_response_schema import validate_action
from spatial_agent.mac import lanes
from test_lanes import SHOW, fixture, raw


def test_tool_vlm_closes_only_its_loop_connections():
    class Client:
        config = SimpleNamespace(compact_traces=True)
        owner = None
        seeds = []

        async def generate_vision_query(self, **kw):
            assert self.owner is None
            self.owner = asyncio.get_running_loop()
            self.seeds.append(kw['usage_session_id'])
            return 'red', {'finish_reason': 'stop'}

        async def close(self):
            assert self.owner == asyncio.get_running_loop()
            self.owner = None

    async def run():
        c = Client()
        vlm = VLMModule(c, 'locate', 'read', '', session_id='s')
        try:
            for _ in range(2):
                assert vlm.ask_with_thinking(Image.new('RGB', (64, 64)), 'Color?') == 'red'
            assert c.seeds == ['s', 's'] and c.owner is None
        finally:
            vlm._executor.shutdown()
    asyncio.run(run())


def test_failed_review_does_not_discard_sibling():
    state, config, calls, _ = fixture([], {'consistency_evaluator': [1]})
    env = config['configurable']
    generate = env['llm_client'].generate
    failed, events = [], []

    async def simulate(messages, **kwargs):
        if kwargs['purpose'] == 'evidence_evaluator':
            failed.append(kwargs['seed'])
            raise TimeoutError('review timed out')
        return await generate(messages, **kwargs)

    env['llm_client'].generate = simulate
    grades = asyncio.run(lanes.evaluate(state, env, [dict(candidate_id='c1', call=SHOW)],
                                       lambda event, **kw: events.append((event, kw))))
    assert len(calls) == len(failed) == len(events) == 1
    assert events[0][0] == 'evaluator_error'
    assert grades['c1']['evidence'] is None and lanes.value(grades['c1']) == 1


def test_extra_action_hidden_after_prose():
    double = raw(SHOW).replace('```json', 'Call:\n```json') + '\n```json\n{}\n```'
    with pytest.raises(ValueError):
        validate_action(double, 0, 'Question?')


def test_omni3d_float_progress_equals_benchmark():
    bench = object.__new__(Omni3DBench)
    sample = SimpleNamespace(answer_type='float', sample_id=1, answer_raw=10, answer='10')
    bench.data = [sample]
    score = bench.evaluate_single(sample, '12')
    assert 0 < score < 1 and score == bench.evaluate({1: '12'})['overall_accuracy']
