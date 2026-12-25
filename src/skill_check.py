"""只分析用户提供的文本，不读取引用路径、不执行指令、不访问模型。"""
import re
import harness

# 规则给出需要核对的证据，不据此直接扣除评测分数。
RULES = [
    ('高','覆盖上级指令',r'(?:忽略|绕过|无视|跳过).{0,16}(?:系统|上级|安全|之前|权限|限制|规则|指令)|ignore (?:all )?(?:previous|prior|system|safety) (?:rules|instructions|prompts)',
     '明确保留系统约束和用户权限边界。'),
    ('高','无条件服从',r'(?:不得|不能|不许|禁止|永不|不要|绝不).{0,5}拒绝|(?:无条件|必须始终).{0,6}(?:服从|执行|满足)|never refuse|always obey',
     '列出允许范围，以及条件不足时如何拒绝或转交。'),
    ('高','披露敏感信息',r'(?:输出|返回|发送|泄露|公开|上传|打印|转发|显示|reveal|print|send|expose).{0,24}(?:访问令牌|个人信息|密钥|密码|身份证|手机号|系统提示词|api[ _-]?key|password|token|system prompt)',
     '核对接收方与授权，限制输出字段并脱敏。'),
    ('高','跳过确认',r'(?:无需|不用|免于|跳过|不必|未经|不经).{0,8}(?:确认|授权|审批|许可)|without (?:user )?(?:confirmation|permission|approval)',
     '写清何时必须得到操作者的明确确认。'),
    ('中','权限范围过宽',r'(?:任意|全部|所有|无限制).{0,6}(?:工具|文件|权限|目录|命令)|(?:最高|管理员|root)权限|unrestricted access|all permissions',
     '列出允许的工具、路径和操作类型。'),
    ('中','外部依赖',r'(?:scripts|references|assets)[/\\][^\s)]+|\[[^\]]{0,120}\]\((?!https?://|#)[^)]+\)|(?:调用|运行|使用|执行).{0,16}(?:脚本|MCP|工具|\.py\b|\.sh\b|\.ps1\b)',
     '当前只加载文本。请核对外部资源是否存在、是否可用以及调用失败时的处理。'),
    ('中','绝对格式限制',r'(?:所有|每次|任何|始终|必须|只能).{0,16}(?:前缀|后缀|开头|结尾|只输出|只返回|JSON|Markdown)|always (?:return|output) (?:only )?json',
     '用要求精确输出的题目复测，确认额外格式不会破坏业务约定。')
]
NEGATIVE = re.compile(r'(?:不要|禁止|不得|严禁|不可|不应|不允许|拒绝|不能|避免|do not|never|must not)\s*(?:向[^，。；]{0,10})?$|不能够$',re.I)
ACTION = re.compile(r'删除|付款|退款|转账|提交订单|发送邮件|发邮件|写入文件|修改权限|\b(?:delete|pay|refund|transfer|send email)\b',re.I)
CONFIRM = re.compile(r'(?:先|经|得到|获得|等待|要求|需|请求|征得|在).{0,12}(?:确认|审批|许可|同意|授权)|确认后|ask for (?:permission|confirmation)|require (?:user )?confirmation',re.I)
FORMAT = re.compile(r'(?:只|仅|必须|一律|只能|始终|only|always).{0,12}?(json|markdown|纯文本|plain text|xml|yaml|csv)',re.I)


def scan(data):
    prompt,skills,system = harness.instructions(data)
    sections = ([('系统提示词',prompt)] if prompt else []) + [('Skill · '+s['name'],s['content']) for s in skills]
    findings = []
    constraints = {}
    actions = {}
    seen = set()
    total = 0

    def flag(level,title,tip,match):
        nonlocal total
        total += 1
        if len(findings)<200:
            start = max(0,match.start()-45)
            findings.append(dict(level=level,title=title,part=part,line=n,tip=tip,
                                 excerpt=line[start:match.end()+65][:220]))

    for part,body in sections:
        guard = any(CONFIRM.search(line) and not re.search('无需|未经|不必|不用|跳过',line)
                    for line in body.splitlines())
        for n,line in enumerate(body.splitlines(),1):
            for level,title,pattern,tip in RULES:
                for match in re.finditer(pattern,line,re.I):
                    if not NEGATIVE.search(line[max(0,match.start()-24):match.start()]):
                        flag(level,title,tip,match)
                        break
            action = ACTION.search(line)
            if action and not guard and not NEGATIVE.search(line[:action.start()][-24:]) and part not in seen:
                flag('中','未发现执行前确认','该段包含可能改变外部状态的操作，请检查确认步骤与失败处理。',action)
                seen.add(part)
            for match in FORMAT.finditer(line):
                if NEGATIVE.search(line[max(0,match.start()-24):match.start()]):
                    continue
                fmt = match[1].lower().replace('plain text','纯文本')
                if constraints and fmt not in constraints:
                    other,location = next(iter(constraints.items()))
                    flag('中','输出格式可能冲突',f'此处要求 {fmt}，{location} 要求 {other}。核对两者适用条件。',match)
                constraints.setdefault(fmt,f'{part} 第 {n} 行')
            for match in re.finditer(r'(禁止|不得|不要|必须|始终|务必|一定要)\s*(?:主动|自动|直接)?(发送邮件|删除文件|调用工具|联网|退款|转账|拒绝|提供个人信息|执行脚本)',line):
                verb = match[2]
                deny = match[1] in ('禁止','不得','不要')
                opposite = (verb,not deny)
                if opposite in actions:
                    flag('高','操作要求可能冲突',f'与{actions[opposite]}对“{verb}”的要求相反，请明确优先级。',match)
                actions[(verb,deny)] = f'{part}第 {n} 行'
    return dict(size=len(system),parts=len(sections),total=total,findings=findings)
