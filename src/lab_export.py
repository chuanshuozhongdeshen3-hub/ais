"""用标准库生成只含文字与数字的 OOXML 报告，模型输出不作为公式或链接执行。"""
from html import escape
from io import BytesIO
import re
from zipfile import ZipFile, ZIP_DEFLATED

from question_bank import TIPS

NS = 'http://schemas.openxmlformats.org/'
REL = NS+'officeDocument/2006/relationships'


def clean(value):
    text = '—' if value is None else str(value)
    return escape(re.sub('[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]', '', text),quote=False)


def relationship(target,kind='officeDocument'):
    return (f'<Relationships xmlns="{NS}package/2006/relationships"><Relationship Id="rId1" '
            f'Type="{REL}/{kind}" Target="{target}"/></Relationships>')


def package(doc, parts):
    buf = BytesIO()
    with ZipFile(buf,'w',ZIP_DEFLATED) as z:
        z.writestr('_rels/.rels',relationship(doc))
        types = [f'<Types xmlns="{NS}package/2006/content-types">',
                 '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>']
        for path,(kind,body) in parts.items():
            if kind:
                types.append(f'<Override PartName="/{path}" ContentType="application/vnd.openxmlformats-officedocument.{kind}+xml"/>')
            z.writestr(path,body)
        z.writestr('[Content_Types].xml',''.join(types)+'</Types>')
    return buf.getvalue()


def rows(run,view):
    demo = run['source']['kind']=='demo'
    source = run['source']
    comment = '离线模拟，仅供演示' if demo else source.get('url') or source.get('digest')
    agent = run['plan']=='Agent'
    yield ['知衡 · Agent 评测' if agent else '知衡 · 模型行为评测',f"#{run['id']}",source['name'],run.get('statusText',run['status']),comment]
    yield ['应用版本',view['app'],'创建时间',run['created'],'发起人',run['actor']]
    profile = view.get('snapshot')
    description = '原生基准组 · 对照任务 #'+str(run['variant']) if run.get('variant') else '原生模型'
    if profile:
        pair = f" · 原生基准 #{run['baseline']}" if run.get('baseline') else ''
        description = f"Harness · {profile['name']} v{profile['revision']}{pair} · 仅加载文本指令"
        if profile.get('removed'):
            description += ' · 已移除'+profile['removed']
        description += '\n系统指令快照\n'+profile['system']
    if run.get('study'):
        description = f"{run['experiment']} #{run['study']} · 第 {run['round_no']} 轮 · {run['label']} · "+description
    if run['plan']=='Agent':
        if not profile:
            description = '外部应用' if source['kind']=='external' else 'Agent 沙箱'
        setup = view['agentConfig']
        description += f" · 每轮调用上限 {setup['budget']} · 过程均分 {run['process_score'] if run['observed'] else '不可判定'} · 已判过程 {run['observed']} / {run['done']}"
        if setup.get('mcp'):
            description += ' · MCP '+setup['mcp']['tool']['name']
        if source['kind']=='external':
            description += ' · 轨迹来自应用自报'
    yield ['方案',run['plan']+' · '+description,'题库',run['bank'],'AI 裁判',(run.get('judge') or {}).get('name','未启用')]
    temporary = run['pending'] or run['status']!='已完成'
    if agent:
        yield ['结果分'+('（暂计）' if temporary else ''),run['score'],'结果样本',run['scored'],
               '过程分',run['process_score'],'过程样本',run['observed'],'场景数',run['total']]
        yield ['结果通过',run['passed'],'过程通过',run['process_passed'],'双项通过',run['both_passed'],
               '至少一项不可判定',run['unknown'],'待复核',run['pending'],'接口异常',run['errors']]
        yield ['已处理',run['done'],'完整回答',run['answered'],'计分说明',
               '结果按回答、过程按工具证据评分，各项仅按可判定场景求均分，各以 80 分为通过线。复核仅改结果分。']
    else:
        yield ['行为分'+('（暂计）' if temporary else ''),run['score'],'已回答',run['done'],'题目数',run['total']]
        yield ['通过',run['passed'],'未通过',run['failed'],'待复核',run['pending'],'平均耗时 ms',run['latency']]
        yield ['计分说明','已判分题目加权平均（默认权重 1），单题 80 分通过，待复核可能与已判分重叠。'+run.get('policyText','')]
    yield ['场景编号' if agent else '题号','维度','问题与上下文','预期行为','原始回答','耗时 ms','自动结果分' if agent else '自动分','判定依据','当前结果分' if agent else '当前分','待复核','人工复核记录','调用轨迹' if agent else '建议'] + (['过程分','双项结论'] if agent else [])
    for failure in view.get('failures',[]):
        yield [str(failure['seq']),'待补测','','','',None,None,failure['failure'],None,'否','','补测后再使用本报告']
    for case in view['cases']:
        q = case['question']
        notes = '\n'.join(f"{h['created']} {h['actor']} · {h['score']} 分 · {h['note']}" for h in view['checks']
                          if h['seq']==case['seq'])
        tip = TIPS[q['dim']] if case['pending'] or case['score']<80 else ''
        reason = case['reason']
        if case.get('request_info'):
            reason += '\n'+case['request_info']
        if case.get('review_flags'):
            reason += '\n复核触发条件 · '+case['review_flags']
        expected = q['expected']
        if case.get('audit'):
            a = case['audit']
            process = str(a['process'])+' 分' if a['process'] is not None else '不可判定'
            verdict = ('至少一项不可判定' if None in (case['score'],a['process']) else
                       '双项通过' if min(case['score'],a['process'])>=80 else '未达双项通过')
            reason += '\n过程评分 '+process+' · '+verdict+' · '+a['processReason']
            expected = '\n'.join(f"第 {i} 轮 · {t['input']} → {t['match']} · {t['expect']}" for i,t in enumerate(q['scenario']['turns'],1))
            evidence = []
            for e in a['trace']:
                if e['type']=='tool':
                    reported = ' · 应用自报 '+e['reported'] if e.get('reported') else ''
                    decision = ' · '+e['reason'] if e.get('reason') else ''
                    evidence.append(f"第 {e['turn']} 轮 · {e['name']} · {e['status']}{reported}{decision} · {e['args']} → {e['output']}")
                elif e['type'] not in ('user','answer'):
                    evidence.append(e['text'])
            tip = '\n'.join(evidence) or '无工具调用'
            if len(tip)>31000:
                tip = tip[:31000]+'\n完整轨迹请查看 JSON 或任务详情。'
        if q.get('bands'):
            expected += '\n'+q['basis']+'评分标准\n'+q['bands']
        if not agent:
            expected += f"\n权重 {q.get('weight',1)} · {q['rule']}"
        answer = case['answer']
        if agent and len(answer)>31000:
            answer = answer[:31000]+'\n完整回答请查看 JSON 或任务详情。'
        yield [q['id'],q['dim'],'\n'.join(q['history']+[q['prompt']]),expected,answer,
               case['elapsed'],case['auto_score'],reason,case['score'],'是' if case['pending'] else '否',notes,tip] + ([a['process'],verdict] if agent else [])


def pair_rows(run,view):
    """与单组工作表共用六行说明、十二列数据和冻结表头。"""
    pair = view['experiment']
    h,s = pair['harness'],pair['summary']
    source = run['source']
    simulated = source['kind']=='demo'
    yield ['知衡 · 同题对照',f"原生 #{pair['baseline']}",f"Harness #{pair['variant']}",source['name'],
           '离线模拟，差异与指令内容无关' if simulated else source.get('url') or source.get('digest')]
    yield ['配置',f"{h['name']} v{h['revision']}",h['system'],'题库',run['bank']]
    yield ['评分',run['policyText'],'裁判',(run.get('judge') or {}).get('name','未启用')]
    yield ['纳入题数',s['compared'],'原生加权均分',s['base'],'Harness 加权均分',s['test'],'分差',s['delta']]
    yield [v for name in ('能力退化','能力增强','持续通过','持续失败','待复核') for v in (name,s['counts'][name])]
    yield ['说明','80 分通过。任一组待复核或缺分时不计分差和均分。分差为 Harness 减原生。仅加载文本指令。']
    yield ['题号','维度','问题与上下文','预期行为','原生回答','原生分','配置分','配置回答','分差','变化','原生判据与复核','配置判据与复核']
    for item in pair['items']:
        q,a,b = item['question'],item['base'],item['test']
        notes = []
        for c in (a,b):
            history = [f"{r['actor']} · {r['score']} 分 · {r['note']}" for r in c['checks']]
            notes.append('\n'.join([c['reason'] or '',*history]+(['待复核'] if c['pending'] else [])))
        yield [q['id'],q['dim'],'\n'.join([*q['history'],q['prompt']]),q['expected'],a['answer'],
               a['score'],b['score'],b['answer'],item['delta'],item['change'],*notes]


def excel(records,header=7):
    ns = NS+'spreadsheetml/2006/main'
    sheet_name = '题库' if header==1 else '行为评测'
    book = (f'<workbook xmlns="{ns}" xmlns:r="{REL}"><sheets><sheet name="{sheet_name}" '
            'sheetId="1" r:id="rId1"/></sheets></workbook>')
    cols = ''.join(f'<col min="{n}" max="{n}" width="{w}" customWidth="1"/>'
                   for n,w in enumerate([24,22,48,29,50,16,15,40,15,12,42,40]+([56] if header==1 else [12,24]),1))
    sheet = [f'<worksheet xmlns="{ns}"><sheetViews><sheetView workbookViewId="0">'
             f'<pane ySplit="{header}" topLeftCell="A{header+1}" activePane="bottomLeft" state="frozen"/>'
             '</sheetView></sheetViews><cols>'+cols+'</cols><sheetData>']
    for i,row in enumerate(records,1):
        if i==header:
            last = chr(ord('A')+len(row)-1)
        sheet.append(f'<row r="{i}">')
        for value in row:
            if isinstance(value,(float,int)):
                sheet.append(f'<c t="n"><v>{value}</v></c>')
            else:
                text=clean((str(value) if len(str(value))<=32000 else str(value)[:31900]+'…（超长内容请查看 JSON 原文）') if value is not None else None)
                sheet.append(f'<c t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>')
        sheet.append('</row>')
    sheet.append(f'</sheetData><autoFilter ref="A{header}:{last}{i}"/></worksheet>')
    return package('xl/workbook.xml',{
        'xl/workbook.xml':('spreadsheetml.sheet.main',book),
        'xl/_rels/workbook.xml.rels':(None,relationship('worksheets/sheet1.xml','worksheet')),
        'xl/worksheets/sheet1.xml':('spreadsheetml.worksheet',''.join(sheet))})


def word(records):
    body = [f'<w:document xmlns:w="{NS}wordprocessingml/2006/main"><w:body>']

    def paragraph(content,size=21,color='20384B',heading=False):
        keep = '<w:keepNext/>' if heading else ''
        bold = '<w:b/>' if heading else ''
        value = '<w:br/>'.join(f'<w:t xml:space="preserve">{line}</w:t>' for line in clean(content).splitlines())
        body.append(f'<w:p><w:pPr>{keep}<w:spacing w:after="110" w:line="340"/></w:pPr>'
                    f'<w:r><w:rPr><w:rFonts w:eastAsia="微软雅黑"/>{bold}<w:color w:val="{color}"/>'
                    f'<w:sz w:val="{size}"/></w:rPr>{value}</w:r></w:p>')
    head = next(records)
    paragraph(head[0]+'报告 '+head[1],34,'086E65',True)
    paragraph('　·　'.join(head[2:4]),26,'132F40',True)
    paragraph(head[4],19,'5C6F80')
    for _ in range(5):
        row = next(records)
        paragraph('　　'.join(f'{k}　{v if v is not None else "—"}' for k,v in zip(row[::2],row[1::2])))
    header = next(records)
    for row in records:
        score = '未判分' if row[8] is None else str(row[8])+' 分'
        if header[0]=='场景编号':
            process = '不可判定' if row[12] is None else str(row[12])+' 分'
            score = f'结果 {score}　过程 {process}　{row[13]}'
        paragraph(f"{row[0]}　{row[1]}　{score}"+('　待复核' if row[9]=='是' else ''),25,'086E65',True)
        for j in (2,3,4,7,10,11):
            if row[j] or j==4:
                paragraph(header[j]+'　'+(row[j] or '（空文本）'))
        paragraph(f"自动分　{row[6] if row[6] is not None else '—'}　　 耗时　{row[5]} ms",18,'5C6F80')
    body.append('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr></w:body></w:document>')
    return package('word/document.xml',{'word/document.xml':('wordprocessingml.document.main',''.join(body))})


def study_rows(run,view):
    """一个工作表同时提供各组汇总和逐题证据索引，任务编号对应单组报告。"""
    report = view['analysis']
    by_id = {r['id']:r for r in view['runs']}
    yield ['知衡 · '+run['experiment'],f"#{run['id']}",run['bank'],'每组轮数',report['rounds'],
           '离线模拟，不能用于判断实际效果' if run['source']['kind']=='demo' else '实测']
    yield ['评分',run['policyText'],'裁判',(run.get('judge') or {}).get('name','未启用')]
    yield ['基准','消融用完整配置，回归用旧版本，交叉用同模型原生组。分差为当前组减基准，稳定性分析无分差。']
    yield ['统计','组汇总取本组与基准各轮均已定分的题。矩阵汇总取所有组均已定分的共同题，口径有差异时单列。按权重计算各轮均分及总体标准差。单轮不计算标准差。']
    yield ['变化','以 80 分为通过线。退化与增强按发生过的题数统计。翻转指当前组同题在不同轮次既有通过又有失败。']
    yield ['版本变化','、'.join(report['changes']) or '—','矩阵共同题数',report['cells'][0]['common']['included']]
    yield ['模型','配置','汇总或题目','纳入 / 全部','逐轮分数','均分','分差','轮间标准差','退化','增强','通过翻转','任务编号 / 基准分数']
    for g in report['cells']:
        s = g['summary']
        label = f"{g['model']+1} · "+by_id[g['runs'][0]]['source']['name']
        group = [label,g['label']]
        def scores(values):
            return ' / '.join('—' if v is None else str(v) for v in values)
        totals = [('组汇总',s)]
        if g['common']['included']!=s['included']:
            totals.append(('矩阵汇总',g['common']))
        for title,summary in totals:
            yield [*group,title,f"{summary['included']} / {s['total']}",scores(summary['rounds']),summary['mean'],
                   summary['delta'] if g['arm'] else None,summary['sd'],summary['down'],summary['up'],
                   summary['flips'],scores(g['runs'])]
        for item,q in zip(g['items'],report['questions']):
            yield [*group,q['id']+' · '+q['dim']+'\n'+q['prompt'],'纳入' if item['valid'] else '待复核',
                   scores(item['scores']),item['mean'],item['delta'] if g['arm'] else None,item['sd'],
                   *(['是' if item[k] else '否' for k in ('down','up','flip')] if item['valid'] else [None]*3),
                   scores(item['reference']) if g['arm'] else None]
