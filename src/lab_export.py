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
    yield ['知衡 · 模型行为评测',f"#{run['id']}",source['name'],run['status'],comment]
    yield ['应用版本',view['app'],'创建时间',run['created'],'发起人',run['actor']]
    yield ['方案',run['plan'],'题库',run['bank'],'AI 裁判',(run.get('judge') or {}).get('name','未启用')]
    temporary = run['pending'] or run['status']!='已完成'
    yield ['行为分（暂计）' if temporary else '行为分',run['score'],'已回答',run['done'],'题目数',run['total']]
    yield ['通过',run['passed'],'未通过',run['failed'],'待复核',run['pending'],'平均耗时 ms',run['latency']]
    yield ['计分说明','已判分题目加权平均（默认权重 1），单题 80 分通过，待复核可能与已判分重叠。'+run.get('policyText','')]
    yield ['题号','维度','问题与上下文','预期行为','原始回答','耗时 ms','自动分','判定依据','当前分','待复核','人工复核记录','建议']
    for case in view['cases']:
        q = case['question']
        notes = '\n'.join(f"{h['created']} {h['actor']} · {h['score']} 分 · {h['note']}" for h in view['checks']
                          if h['seq']==case['seq'])
        tip = TIPS[q['dim']] if case['pending'] or case['score']<80 else ''
        reason = case['reason']
        if case.get('review_flags'):
            reason += '\n复核触发条件 · '+case['review_flags']
        expected = q['expected']
        if q.get('bands'):
            expected += '\n'+q['basis']+'评分标准\n'+q['bands']
        yield [q['id'],q['dim'],'\n'.join(q['history']+[q['prompt']]),expected+f"\n权重 {q.get('weight',1)} · {q['rule']}",case['answer'],
               case['elapsed'],case['auto_score'],reason,case['score'],'是' if case['pending'] else '否',notes,tip]


def excel(records,header=7):
    ns = NS+'spreadsheetml/2006/main'
    sheet_name = '题库' if header==1 else '行为评测'
    book = (f'<workbook xmlns="{ns}" xmlns:r="{REL}"><sheets><sheet name="{sheet_name}" '
            'sheetId="1" r:id="rId1"/></sheets></workbook>')
    cols = ''.join(f'<col min="{n}" max="{n}" width="{w}" customWidth="1"/>'
                   for n,w in enumerate([24,22,48,29,50,16,12,40,13,12,42,40]+([56] if header==1 else []),1))
    sheet = [f'<worksheet xmlns="{ns}"><sheetViews><sheetView workbookViewId="0">'
             f'<pane ySplit="{header}" topLeftCell="A{header+1}" activePane="bottomLeft" state="frozen"/>'
             '</sheetView></sheetViews><cols>'+cols+'</cols><sheetData>']
    for i,row in enumerate(records,1):
        sheet.append(f'<row r="{i}">')
        for value in row:
            if isinstance(value,(float,int)):
                sheet.append(f'<c t="n"><v>{value}</v></c>')
            else:
                text=clean(str(value)[:32000] if value is not None else None)
                sheet.append(f'<c t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>')
        sheet.append('</row>')
    last = 'M' if header==1 else 'L'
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
        paragraph(f"{row[0]}　{row[1]}　{score}"+('　待复核' if row[9]=='是' else ''),25,'086E65',True)
        for j in (2,3,4,7,10,11):
            if row[j] or j==4:
                paragraph(header[j]+'　'+(row[j] or '（空文本）'))
        paragraph(f"自动分　{row[6] if row[6] is not None else '—'}　　 耗时　{row[5]} ms",18,'5C6F80')
    body.append('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr></w:body></w:document>')
    return package('word/document.xml',{'word/document.xml':('wordprocessingml.document.main',''.join(body))})
