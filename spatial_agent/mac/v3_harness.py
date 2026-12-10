"""Shared v3 planning-status and fresh visual termination paths."""
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from spatial_agent.nodes.plan_node import plan_node
from spatial_agent.mac.notool import fresh_answer


async def observed_plan(state, config: RunnableConfig):
    env=config['configurable']
    attempts=[]
    errors=[]
    class Planner:
        async def generate(self, messages, **kwargs):
            try:
                raw, reasoning, meta = await env['llm_client'].generate(
                    messages, **kwargs, purpose='planning', return_metadata=True)
            except Exception as exc:
                errors.append(exc)
                raise
            attempts.append(meta)
            return raw, reasoning
    result=await plan_node(state,{**config,'configurable':{**env,'llm_client':Planner()}})
    if errors:
        raise errors[0]
    if attempts:
        status=attempts[0]
        if env.get('logger'):
            env['logger'].log_step(state['session_id'],dict(event_type='planning_status',**status))
        if status['output_empty'] or status['output_truncated']:
            note=HumanMessage(content='Planning output status: '+str(status['finish_reason'])+
                             ('; empty plan.' if status['output_empty'] else '; plan is incomplete.'))
            result['messages']=[*result.get('messages',[]),note]
    return result


async def fresh_terminate(state, config: RunnableConfig):
    env=config['configurable']
    reason=('max_steps' if state['step_count']>=state['max_steps'] else
            'max_failures' if state['failure_count']>=state['max_failures'] else 'max_tool_calls')
    answer, meta=await fresh_answer(env['llm_client'],env['agent_config'],env['key_frames'],
                                    state['instruction'],state['session_id'])
    if env.get('logger'):
        env['logger'].log_step(state['session_id'],dict(event_type='termination',reason=reason,
                               fallback_method='fresh_notool',**meta))
    return dict(final_answer=dict(text=answer,raw_value=answer,mode='narrative'),termination_reason=reason)
