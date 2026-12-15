"""Seeded vLLM requests with measured budgets and checked teacher-forced action likelihoods."""
import hashlib
import json
import math

import httpx

def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',',':'), allow_nan=False)

def stable_seed(seed,*parts):
    data=canonical([seed,*parts]).encode()
    return int.from_bytes(hashlib.sha256(data).digest()[:4],'big')

class Wire:
    def __init__(self,url,model,emit):
        self.http=httpx.AsyncClient(base_url=url.rstrip('/').removesuffix('/v1'),timeout=httpx.Timeout(3600,connect=30),trust_env=False)
        self.model=model
        self.mm_kwargs={}
        self.parser=None
        self.schema_last=False
        self.emit=emit

    async def post(self,path,body):
        if 'messages' in body and self.mm_kwargs and any(isinstance(m.get('content'),list) for m in body['messages']):
            body = dict(body, mm_processor_kwargs=self.mm_kwargs)
        response=await self.http.post(path,json={'model':self.model,**body})
        if response.is_error:
            raise RuntimeError(f"{path} HTTP {response.status_code}: {response.text[:600]}")
        response.raise_for_status()
        return response.json()

    async def verify_ordered_template(self):
        # A stock Qwen template ignores the flag and would duplicate the XML instructions.
        tool=dict(type='function', function=dict(name='ocr', parameters={'type':'object'}))
        body=dict(messages=[dict(role='user',content='Check.')],tools=[tool],tool_choice='auto',
                  add_generation_prompt=True,chat_template_kwargs={'enable_thinking':False})
        normal=(await self.post('/tokenize',body))['tokens']
        body['chat_template_kwargs']=dict(enable_thinking=False,muse_schema_last=True)
        ordered=(await self.post('/tokenize',body))['tokens']
        if len(ordered)>=len(normal):
            raise ValueError('Server lacks the MuSE schema-last template. Use the generated --chat-template.')

    async def generation(self,messages,temperature,seed,budget,stage,*,schema=None,tools=None,n=1):
        body=dict(messages=messages,chat_template_kwargs={'enable_thinking':False})
        if tools:
            if self.schema_last:body['chat_template_kwargs']['muse_schema_last']=True
            body.update(tools=tools,tool_choice='auto')
        tokens=(await self.post('/tokenize',dict(body,add_generation_prompt=True)))['tokens']
        available=65536-256-len(tokens)
        if available < min(budget,1024):
            raise RuntimeError(f'{stage}: context exhausted ({len(tokens)} input tokens)')
        if tools and self.parser is not None:
            body['tool_choice']='none'
            alternate=(await self.post('/tokenize',dict(body,add_generation_prompt=True)))['tokens']
            if alternate!=tokens:
                raise RuntimeError('Native tool prompt changed between auto and client-parsed rendering')
            body['skip_special_tokens']=False
            body['return_token_ids']=True
        if schema:
            body['response_format']=schema
        if tools:
            body['logit_bias']={147926:-100,151478:-100,30543:-100}
        if n != 1:
            body['n'] = n
        result=await self.post('/v1/chat/completions',dict(body,max_tokens=min(budget,available),temperature=temperature,seed=seed))
        choices=sorted(result['choices'], key=lambda item: item.get('index',0))
        if [item.get('index',0) for item in choices] != list(range(n)):
            raise ValueError('Incomplete or duplicate completion indices')
        replies=[]
        for choice in choices:
            self.emit('generation',stage=stage,seed=seed,temperature=temperature,input_tokens=len(tokens),requested=budget,effective=min(budget,available),finish=choice['finish_reason'],**({'choice_index':choice['index'],'n':n} if n>1 else {}))
            message=choice['message']
            if tools and self.parser is not None and choice['finish_reason'] != 'length':
                if result.get('prompt_token_ids')!=tokens:
                    raise RuntimeError('Generation prefix differs from verified native tool prompt')
                from vllm.entrypoints.openai.chat_completion.protocol import ChatCompletionRequest
                request=ChatCompletionRequest(model=self.model,messages=[],tools=tools)
                parsed=self.parser.extract_tool_calls(message.get('content') or '',request)
                message=dict(content=(parsed.content or '').removesuffix('<|im_end|>'),tool_calls=[t.model_dump() for t in parsed.tool_calls])
            replies.append((message,choice['finish_reason']))

        return replies[0] if n==1 else replies

    async def logits(self,context,calls):
        from .prompts import BASE
        prefix=None
        scores=[]
        for call in calls:
            action=canonical(call)
            suffix=(await self.post('/tokenize',dict(prompt=action,add_special_tokens=False)))['tokens']
            messages=[*context,dict(role='user',content=BASE),dict(role='assistant',content=action)]
            body=await self.post('/v1/chat/completions',dict(messages=messages,continue_final_message=True,
                add_generation_prompt=False,chat_template_kwargs={'enable_thinking':False},temperature=0,max_tokens=1,
                return_token_ids=True,prompt_logprobs=1,detokenize=False))
            ids,rows=body['prompt_token_ids'],body['prompt_logprobs']
            start=len(ids)-len(suffix)
            if not suffix or start<1 or ids[start:]!=suffix or len(ids)!=len(rows) or (prefix is not None and prefix!=ids[:start]):
                raise ValueError('Canonical action boundary or shared prefix mismatch')
            prefix=ids[:start]
            values=[rows[start+i][str(token)]['logprob'] for i,token in enumerate(suffix)]
            if not all(map(math.isfinite,values)):
                raise ValueError('Missing or nonfinite true-token logprob')
            scores.append(sum(values)/len(values))
            self.emit('base_score',action=call,mean=scores[-1],length=len(values),prefix_hash=hashlib.sha256(canonical(prefix).encode()).hexdigest())
        return scores
