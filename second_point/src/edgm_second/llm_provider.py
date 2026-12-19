"""Configurable Chat Completions wire adapter and isolated provider doubles.

No service capability is inferred from an 'OpenAI-compatible' label. Default
prompt_json sends no response_format; other modes require explicit opt-in and
successful responses remain locally validated. No credentials enter receipts.
"""
import json
import os
import re
import socket
import time
import math
import urllib.error
import urllib.request
from urllib.parse import urlsplit
from typing import Protocol
from .llm_semantics import output_schema,PROMPT,PROMPT_VERSION,VERSION,validate_output
from .reward_history import canonical,atomic
from .source_edit import digest

REAL='REAL_LLM'
DOUBLE='LLM_TEST_DOUBLE'

TOKEN_FIELDS = ("prompt_tokens", "completion_tokens", "total_tokens")


def token_usage(envelope):
    usage = envelope.get("usage")
    if not isinstance(usage, dict):
        return {}
    counts = {field: usage[field] for field in TOKEN_FIELDS
              if type(usage.get(field)) is int and usage[field] >= 0}
    for group, field in (("prompt_tokens_details", "cached_tokens"),
                         ("completion_tokens_details", "reasoning_tokens")):
        details = usage.get(group)
        value = details.get(field) if isinstance(details, dict) else None
        if type(value) is int and value >= 0:
            counts[field] = value
    return counts


class LLMProvider(Protocol):
    kind:str
    def identity(self): ...
    def generate(self,payload): ...


def config_from_env(env=None):
    env=os.environ if env is None else env
    config=dict(provider=env.get('LLM_PROVIDER','chat-completions-compatible'),base_url=env.get('LLM_BASE_URL',''),model=env.get('LLM_MODEL',''),
        requested_model_version=env.get('LLM_MODEL_VERSION','unspecified'),chat_path=env.get('LLM_CHAT_PATH','/chat/completions'),
        output_mode=env.get('LLM_OUTPUT_MODE','prompt_json'),temperature=0,max_tokens=2048,timeout_seconds=45,max_attempts=3,
        retry_policy='same input/prompt/config; retry429/5xx/network/timeout/invalid output up to3; no retry auth/other4xx; no diagnostic-driven retries',
        selected_response_rule='first locally VALID complete response, never chosen by later diagnostics',api_key_present=bool(env.get('LLM_API_KEY')))
    temperature=env.get('LLM_TEMPERATURE','0')
    try:
        config['temperature']=None if temperature=='omit' else float(temperature)
        config['max_tokens']=int(env.get('LLM_MAX_OUTPUT_TOKENS','2048'))
        config['timeout_seconds']=float(env.get('LLM_TIMEOUT_SECONDS','45'))
    except (ValueError,TypeError):raise ValueError('INVALID_INFERENCE_PARAMETERS') from None
    if (config['temperature'] is not None and (not math.isfinite(config['temperature']) or not 0<=config['temperature']<=2)) or config['max_tokens']<1:raise ValueError('INVALID_INFERENCE_PARAMETERS')
    if not math.isfinite(config['timeout_seconds']) or config['timeout_seconds']<=0:raise ValueError('INVALID_TIMEOUT')
    config['token_parameter']=env.get('LLM_TOKEN_PARAMETER','max_tokens');config['retry_delays_seconds']=[1,2]
    if config['token_parameter'] not in ('max_tokens','max_completion_tokens'):raise ValueError('INVALID_TOKEN_PARAMETER')
    if config['output_mode'] not in ('prompt_json','json_object','json_schema'):raise ValueError('OUTPUT_MODE_NOT_SUPPORTED')
    if (thinking := env.get("LLM_ENABLE_THINKING")) is not None:
        if thinking not in ("true", "false"):
            raise ValueError("INVALID_ENABLE_THINKING")
        config["enable_thinking"] = thinking == "true"
    if config['base_url']:
        u=urlsplit(config['base_url'])
        if u.scheme not in ('https','http') or not u.netloc or u.username or u.password or u.query or u.fragment:raise ValueError('UNSAFE_BASE_URL_CONFIG')
    if not config['chat_path'].startswith('/') or '?' in config['chat_path'] or '#' in config['chat_path']:raise ValueError('INVALID_CHAT_PATH')
    config['ready']=bool(config['base_url'] and config['model'] and config['api_key_present'])
    config['service_capability_verified']=False
    return config


def config_from_local_file(path):
    """Read literal dotenv values without shell evaluation or secret logging."""
    import shlex
    from pathlib import Path
    env={}
    for line in Path(path).read_text().splitlines():
        line=line.strip().removeprefix('export ')
        if not line or line.startswith('#') or '=' not in line:continue
        name,value=line.split('=',1)
        if name.strip().startswith('LLM_'):
            parts=shlex.split(value,comments=True)
            if len(parts)!=1:raise ValueError('INVALID_LOCAL_CONFIG_VALUE')
            env[name.strip()]=parts[0]
    return config_from_env(env),env.get('LLM_API_KEY','')


def http_transport(url,body,key,timeout):
    request=urllib.request.Request(url,data=body,headers={'Content-Type':'application/json','Authorization':'Bearer '+key},method='POST')
    # Do not forward credentials across redirects or save headers/request objects.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    with urllib.request.build_opener(NoRedirect).open(request,timeout=timeout) as response:return response.read().decode('utf-8')


class ProviderError(Exception):
    def __init__(self, code, retryable, raw_response=None):
        self.code = code
        self.retryable = retryable
        self.raw_response = raw_response
        super().__init__(code)


class ChatProvider:
    def __init__(self,config,key,*,transport=http_transport,evidence_kind=REAL,contract=None):
        if evidence_kind not in (REAL,DOUBLE) or (transport is not http_transport and evidence_kind!=DOUBLE):raise ValueError('INJECTED_TRANSPORT_REQUIRES_TEST_DOUBLE')
        if not config['ready'] or not key:raise ValueError('REAL_LLM_CONFIGURATION_MISSING')
        self.config=dict(config);self._key=key;self.transport=transport;self.kind=evidence_kind;self.contract=contract
    def identity(self):
        identity=dict(self.config,evidence_kind=self.kind,adapter='chat-completions-wire-v1')
        if self.contract is not None:identity['semantic_contract']=self.contract.identity()
        return identity
    def sanitize(self,text):
        text=str(text).replace(self._key,'<REDACTED>')
        return re.sub(r'Bearer\s+[^\s"\\]+','<REDACTED_AUTH>',text,flags=re.I)
    def generate(self,payload):
        prompt=self.contract.prompt if self.contract is not None else PROMPT
        schema=self.contract.output_schema() if self.contract is not None else output_schema()
        body=dict(model=self.config['model'],messages=[dict(role='system',content=prompt),dict(role='user',content=canonical(payload).decode())],temperature=self.config['temperature'],max_tokens=self.config['max_tokens'],stream=False)
        if self.config.get('explicit_output_contract'):
            body['messages'][0]['content']+='\nRequired JSON output schema:\n'+canonical(schema).decode()
        if 'enable_thinking' in self.config:
            body['enable_thinking']=self.config['enable_thinking']
        body.pop('max_tokens');body[self.config['token_parameter']]=self.config['max_tokens']
        if self.config['temperature'] is None:body.pop('temperature')
        mode=self.config['output_mode']
        if mode=='json_object':body['response_format']=dict(type='json_object')
        elif mode=='json_schema':body['response_format']=dict(type='json_schema',json_schema=dict(name='c11_semantic_grades',strict=True,schema=schema))
        try:
            raw=self.transport(self.config['base_url'].rstrip('/')+self.config['chat_path'],canonical(body),self._key,self.config['timeout_seconds'])
        except urllib.error.HTTPError as exc:
            raw_error = None
            if self.config.get("capture_http_error_body"):
                try:
                    raw_error = self.sanitize(exc.read().decode("utf-8", errors="replace"))
                except (OSError, AttributeError):
                    pass
            raise ProviderError("HTTP_" + str(exc.code), exc.code == 429 or 500 <= exc.code <= 599,
                                raw_error) from None
        except (TimeoutError,socket.timeout):raise ProviderError('TIMEOUT',True) from None
        except (urllib.error.URLError,OSError):raise ProviderError('NETWORK_ERROR',True) from None
        safe=self.sanitize(raw)
        metadata = {}
        try:
            envelope = json.loads(safe)
            if not isinstance(envelope, dict):
                raise ValueError("INVALID_ENVELOPE")
            metadata = dict(usage=token_usage(envelope), response_id=envelope.get("id"),
                            returned_model=envelope.get("model"),
                            reported_model_version=envelope.get("system_fingerprint") or "not_reported")
            choice = envelope["choices"][0]
            message = choice["message"]
            if not isinstance(message, dict):
                raise ValueError("INVALID_MESSAGE")
            metadata["finish_reason"] = choice.get("finish_reason")
            if message.get('refusal'):return dict(request=body,raw_response=safe,content='',status='REFUSAL',retryable=False,**metadata)
            if choice.get('finish_reason')!='stop':return dict(request=body,raw_response=safe,content='',status='INCOMPLETE_OUTPUT',retryable=True,**metadata)
            content=message['content']
            if not isinstance(content,str):raise ValueError('NON_TEXT_CONTENT')
            return dict(request=body,raw_response=safe,content=content,status='RECEIVED',retryable=False,**metadata)
        except (ValueError,KeyError,IndexError,TypeError):return dict(request=body,raw_response=safe,content='',status='INVALID_WIRE_RESPONSE',retryable=True,**metadata)


class FixedTestProvider:
    kind=DOUBLE
    def identity(self):return dict(evidence_kind=self.kind,provider='fixed-local-fixture',model='NOT_A_REAL_MODEL',model_version='fixture-v1',max_attempts=3,temperature=0)
    def generate(self,payload):
        value=dict(constraint_interaction=1,diagnostic_attribution_complexity=2,semantic_context_interaction=1,diagnostic_recovery_complexity=0,prior_priority=2,
            evidence_node_ids=[payload['nodes'][0]['node_id']],evidence_relation_ids=[payload['relations'][0]['relation_id']],verified_claims=[payload['facts'][0]],
            reasoning_summary='HEURISTIC: synthetic adapter exercise only; these are NOT actual semantic judgments or LLM outputs.')
        return dict(request=dict(input=payload,prompt_version=PROMPT_VERSION),raw_response=json.dumps(value),content=json.dumps(value),status='RECEIVED',retryable=False,returned_model='NOT_A_REAL_MODEL',reported_model_version='fixture-v1')


class FeatureCache:
    def __init__(self,root,provider,*,sleeper=time.sleep):
        self.root=__import__('pathlib').Path(root);self.provider=provider;self.root.mkdir(parents=True,exist_ok=True);self.requests=0;self.hits=0;self.sleeper=sleeper
        self.contract=getattr(provider,'contract',None)
    def contract_metadata(self):
        if self.contract is not None:return self.contract.identity()
        return dict(prompt_version=PROMPT_VERSION,prompt_sha256=digest(PROMPT.encode()),output_schema_version=VERSION,output_schema_sha256=digest(canonical(output_schema())))
    def validate(self,text,payload):
        return self.contract.validate(text,payload) if self.contract is not None else validate_output(text,payload)
    def key(self,payload):
        return digest(canonical(dict(input_sha256=digest(canonical(payload)),provider=self.provider.identity(),**self.contract_metadata())))
    def obtain(self,payload,*,repeat_id=None):
        key=self.key(payload);name=key if repeat_id is None else key+'.repeat_'+str(repeat_id)
        path=self.root/(name+'.json')
        if path.exists():
            self.hits+=1
            receipt=json.loads(path.read_text());body={k:v for k,v in receipt.items() if k!='receipt_sha256'}
            if receipt.get('receipt_sha256')!=digest(canonical(body)) or receipt['cache_key']!=key or receipt['input_sha256']!=digest(canonical(payload)) or receipt['provider']!=self.provider.identity():raise ValueError('LLM_CACHE_CORRUPT')
            if receipt['status']=='VALID':self.validate(json.dumps(receipt['output']),payload)
            return receipt
        attempts=[];output=None;status='FAILED'
        for number in range(1,self.provider.identity().get('max_attempts',3)+1):
            try:
                self.requests+=1
                result=self.provider.generate(payload);attempt=dict(number=number,**result)
                retry=result.get('retryable',False)
                if result['status']=='RECEIVED':
                    try:
                        checked=self.validate(result['content'],payload);status=checked['status'];attempt['validation']=checked;output=checked['value'];retry=status!='VALID'
                    except (ValueError,TypeError,KeyError) as exc:attempt['validation_error']=str(exc);retry=True;status='INVALID_OUTPUT'
                else:status=result['status']
            except ProviderError as exc:attempt=dict(number=number,status=exc.code);status=exc.code;retry=exc.retryable
            attempts.append(attempt)
            if status=='VALID' or not retry:break
            if number<self.provider.identity().get('max_attempts',3):self.sleeper([1,2][min(number-1,1)])
        metadata=self.contract_metadata()
        body=dict(schema_version='llm-cache-v1',cache_key=key,input_sha256=digest(canonical(payload)),provider=self.provider.identity(),prompt_version=metadata['prompt_version'],
            output_schema_version=metadata['output_schema_version'],status=status,output=output if status=='VALID' else None,attempts=attempts,selected_attempt=attempts[-1]['number'] if status=='VALID' else None,
            repeat_id=repeat_id,semantic_review_status='REQUIRES_HUMAN_REVIEW' if status=='VALID' else 'UNAVAILABLE')
        safe=canonical(body).decode()
        if hasattr(self.provider,'sanitize'):safe=self.provider.sanitize(safe)
        body=json.loads(safe);body['receipt_sha256']=digest(canonical(body));atomic(path,canonical(body)+b'\n');return body
