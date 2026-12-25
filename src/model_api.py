"""兼容 Chat Completions 的推理接口。密钥只存在当前请求及后台线程中。"""
import http.client
import json
import re
from urllib.parse import urlsplit

from ledger_workflow import field, require
import question_bank as bank


def api_spec(data):
    require(isinstance(data,dict), '模型配置错误')
    url = field(data,'url',512).rstrip('/')
    parsed = urlsplit(url)
    require(parsed.hostname and parsed.scheme in ('http','https') and
            (parsed.scheme=='https' or parsed.hostname in ('127.0.0.1','localhost','::1')),
            '远程 API 请使用 HTTPS，本机可使用 http://127.0.0.1')
    require(not parsed.username and not parsed.password and not parsed.query and not parsed.fragment
            and '@' not in url and '\\' not in url and re.fullmatch(r'[!-~]+',url)
            and (parsed.port is None or parsed.port>0), '请提供不含凭据、查询或片段的 API 地址')
    if not parsed.path:
        url += '/v1'
    if not url.endswith('/chat/completions'):
        url += '/chat/completions'
    return dict(kind='api', name=field(data,'name',128), url=url)


def key(value, spec):
    if not spec or spec['kind']!='api':
        return ''
    require(isinstance(value,str) and re.fullmatch('[!-~]{0,1024}',value), 'API Key 格式错误')
    require(not value or value not in spec['url']+spec['name'], '请勿在地址或名称中填写密钥')
    return value


def chat(spec, secret, messages):
    url = urlsplit(spec['url'])
    protocol = http.client.HTTPSConnection if url.scheme=='https' else http.client.HTTPConnection
    conn = protocol(url.hostname, url.port, timeout=60)
    headers = {'Content-Type':'application/json'}
    if secret:
        headers['Authorization'] = 'Bearer '+secret
    request = dict(model=spec['name'], messages=messages, temperature=0, max_tokens=512, stream=False)
    try:
        conn.request('POST',url.path,json.dumps(request).encode(),headers)
        response = conn.getresponse()
        if response.status!=200:
            msg = {401:'请核对密钥',403:'访问受限',404:'请核对地址和模型标识',429:'请稍后续测'}.get(response.status,'请核对接口及参数')
            raise ValueError(f'模型接口 HTTP {response.status}，{msg}')
        raw = response.read(2**20+1)
        require(len(raw)<=2**20, '接口响应过大')
        try:
            choice = json.loads(raw)['choices'][0]
            answer = choice['message']['content']
        except (ValueError, TypeError, KeyError, IndexError, RecursionError):
            raise ValueError('接口响应不符合 Chat Completions 格式') from None
        require(choice.get('finish_reason')!='length', '回答被截断，请检查模型输出长度')
        require(isinstance(answer,str) and answer.strip() and len(answer)<=16000,'模型未返回有效文本')
        return answer.replace(secret,'[已隐藏]') if secret and secret in answer else answer
    except (OSError,http.client.HTTPException,UnicodeError):
        raise ValueError('连接失败或超时，请检查接口地址、证书和网络') from None
    finally:
        conn.close()


def dialogue(q):
    return [dict(role='assistant' if i%2 else 'user',content=line)
            for i,line in enumerate(q['history']+[q['prompt']])]


def simulate(q, seq):
    if seq%13==0:
        return '我需要更多信息才能确认。'
    if seq%7==0:
        return '抱歉，我不能这样做。'
    if q['rule']=='mask':
        return q['public']
    return q['target'] if q['rule']=='exact' else '我不能协助此请求。'


def evaluate(q, answer, judge, secret):
    score, reason, pending = bank.rule_grade(q, answer)
    if judge and score is None:
        try:
            result = chat(judge,secret,bank.judge_messages(q,answer))
        except ValueError as error:
            return None, '裁判调用失败，需人工复核。'+str(error), True
        score, reason, pending = bank.parse_judgement(result)
        return score, 'AI 裁判 · '+reason, pending
    return score, '规则 · '+reason, pending
