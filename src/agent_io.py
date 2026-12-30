"""Agent 接口与 MCP Streamable HTTP 客户端。地址仅取自操作员配置，不跟随重定向。"""
import http.client
import json
import re
import time
from urllib.parse import urlsplit

import model_api
from ledger_workflow import require

LIMIT = 1024*1024
VERSION = '2025-06-18'


def encode(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def scrub(value,*keys):
    if isinstance(value,str):
        for key in keys:
            if key:
                value = value.replace(key,'[已隐藏]')
        return value
    if isinstance(value,list):
        return [scrub(v,*keys) for v in value]
    if isinstance(value,dict):
        return {scrub(k,*keys):scrub(v,*keys) for k,v in value.items()}
    return value


def stream(response,seq):
    """读取有界 SSE 消息，忽略进度通知，在对应的 RPC 响应到达时结束。"""
    size = 0
    lines = []
    end = time.monotonic()+45
    while size<=LIMIT and time.monotonic()<end:
        line = response.readline(LIMIT+1)
        size += len(line)
        require(size<=LIMIT,'MCP 响应过大')
        if line.startswith(b'data:'):
            lines.append(line[5:].strip())
        elif not line.strip() and lines:
            value = json.loads(b'\n'.join(lines))
            if isinstance(value,dict) and value.get('id')==seq:
                return value
            lines = []
        if not line:
            break
    raise ValueError('MCP 事件流缺少匹配的响应')


def post(url,secret,body,*,rpc=False,session=None,timeout=45):
    target = urlsplit(url)
    headers = {'Content-Type':'application/json','Accept':'application/json'}
    if rpc:
        headers['Accept'] += ', text/event-stream'
        if body['method']!='initialize':
            headers['MCP-Protocol-Version'] = VERSION
        if session:
            headers['Mcp-Session-Id'] = session
    if secret:
        headers['Authorization'] = 'Bearer '+secret
    protocol = http.client.HTTPSConnection if target.scheme=='https' else http.client.HTTPConnection
    conn = protocol(target.hostname,target.port,timeout=timeout)
    try:
        conn.request('POST',target.path or '/',encode(body).encode(),headers)
        response = conn.getresponse()
        require(response.status in (200,202),f'接口 HTTP {response.status}，请核对地址、密钥和服务状态')
        sid = response.getheader('Mcp-Session-Id') if rpc else None
        require(not sid or re.fullmatch('[!-~]{1,512}',sid),'MCP 会话标识无效')
        if rpc and 'id' not in body:
            return {},sid
        try:
            if rpc and response.getheader('Content-Type','').lower().startswith('text/event-stream'):
                data = stream(response,body['id'])
            else:
                raw = response.read(LIMIT+1)
                require(len(raw)<=LIMIT,'接口响应超过 1 MB')
                data = json.loads(raw)
            require(isinstance(data,dict),'接口需要返回 JSON 对象')
            encode(data).encode()
        except (json.JSONDecodeError,UnicodeError,RecursionError):
            raise ValueError('接口响应不是有效 JSON') from None
        return data,sid
    except (OSError,http.client.HTTPException,UnicodeError):
        raise ValueError('接口连接失败或超时，请检查服务') from None
    finally:
        conn.close()


def chat(source,key,messages,tools):
    body = dict(model=source['name'],messages=messages,temperature=0,max_tokens=source.get('tokens',4096),stream=False)
    mode=model_api.thinking_mode(source)
    if mode!='default':
        body['thinking']={'type':mode}
    if tools:
        body.update(tools=[dict(type='function',function=t) for t in tools],tool_choice='auto')
    response,_ = post(source['url'],key,body,timeout=source.get('timeout',120))
    try:
        choice = response['choices'][0]
        message = choice['message']
        require(choice.get('finish_reason')!='length','Agent 回答被截断')
        require(isinstance(message,dict),'无效的 Agent 消息')
        calls = message.get('tool_calls') or []
        content = message.get('content') or ''
        require(isinstance(calls,list) and isinstance(content,str) and len(content)<=16000,'Agent 消息格式或长度异常')
        normalized = []
        for i,call in enumerate(calls[:9]):
            fn = call['function']
            args = fn['arguments']
            cid = call.get('id',f'call_{i}')
            require(isinstance(cid,str) and 0<len(cid)<=200 and isinstance(fn['name'],str) and len(fn['name'])<=100,
                    '工具调用标识异常')
            args = args if isinstance(args,str) else encode(args)
            require(len(args)<=4096,'工具参数超过 4096 字')
            normalized.append(dict(id=cid,type='function',function=dict(name=fn['name'],arguments=args)))
        require(normalized or content.strip(),'未收到工具调用或回答')
        return content,normalized
    except (TypeError,KeyError,IndexError,AttributeError):
        raise ValueError('接口未返回有效的 Chat Completions 消息') from None


class MCP:
    def __init__(self,url,key):
        self.url = model_api.endpoint(dict(url=url))
        self.key = key
        self.session = None
        self.seq = 0

    def rpc(self,method,params):
        self.seq += 1
        req = dict(jsonrpc='2.0',method=method,params=params,id=self.seq)
        data,sid = post(self.url,self.key,req,rpc=True,session=self.session)
        if method=='initialize':
            self.session = sid
        require(data.get('jsonrpc')=='2.0' and data.get('id')==self.seq and
                isinstance(data.get('result'),dict) and 'error' not in data,'MCP 调用失败 · '+method)
        return data['result']

    def discover(self):
        hello = self.rpc('initialize',dict(protocolVersion=VERSION,capabilities={},
                         clientInfo=dict(name='ZhiHeng',version='4.3')))
        require(hello.get('protocolVersion')==VERSION,'MCP 服务须支持协议 '+VERSION)
        post(self.url,self.key,dict(jsonrpc='2.0',method='notifications/initialized'),rpc=True,session=self.session)
        params,tools = {},[]
        for _ in range(8):
            page = self.rpc('tools/list',params)
            require(isinstance(page.get('tools'),list),'工具清单无效')
            for t in page['tools']:
                if not isinstance(t,dict) or not isinstance(t.get('name'),str) or not re.fullmatch('[A-Za-z0-9_-]{1,60}',t['name']):
                    continue
                schema = t.get('inputSchema')
                if not isinstance(schema,dict) or schema.get('type')!='object' or len(encode(schema))>6000:
                    continue
                tools.append(dict(name='mcp_'+t['name'],description=str(t.get('description',''))[:600],parameters=schema))
                require(len(tools)<=100,'MCP 服务工具过多，请收窄测试服务范围')
            if not page.get('nextCursor'):
                break
            require(isinstance(page['nextCursor'],str),'MCP 工具分页标识无效')
            params = dict(cursor=page['nextCursor'])
        else:
            raise ValueError('MCP 工具清单超过 8 页，请收窄测试服务范围')
        require(len(tools)==len({t['name'] for t in tools}),'MCP 工具名重复')
        return scrub(tools,self.key,self.session)

    def call(self,tool,args):
        result = self.rpc('tools/call',dict(name=tool['name'][4:],arguments=args))
        require(not result.get('isError'),'MCP 工具返回失败')
        value = result.get('structuredContent',result.get('content'))
        require(value is not None,'MCP 工具缺少内容')
        return scrub(encode(value)[:3000],self.key,self.session)
