"""仅交换题库模板的数据，不执行电子表格公式。"""
from base64 import b64decode, b64encode
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile
import re

from lab_export import excel
from ledger_workflow import require

HEADER = ['维度','题目','评分方式','答案或预期行为','分档','权重','风险','标签','启用','隐藏编号','历史提问','历史回答','单题判据']


def export(items):
    records = [HEADER]
    for q in items:
        records.append([q['dim'],q['prompt'],q['rule'],q['expected'],q['levels'],q['weight'],
                        q['risk'],q['tags'],'是' if q['enabled'] else '否',q.get('secret',''),
                        *(q['history'] or ['','']),q.get('rubric','')])
    return b64encode(excel(records,header=1)).decode()


def xml(z,path):
    require(z.getinfo(path).file_size<=16*1024*1024,'工作表过大')
    raw = z.read(path)
    require(b'<!DOCTYPE' not in raw and b'\0' not in raw,'不支持此 XML 格式')
    return ET.fromstring(raw)


def strings(node):
    return ''.join(t.text or '' for t in node.iterfind('.//{*}t'))


def unpack(payload):
    with ZipFile(BytesIO(b64decode(payload,validate=True))) as z:
        shared = [strings(x) for x in xml(z,'xl/sharedStrings.xml')] if 'xl/sharedStrings.xml' in z.namelist() else []
        sheet = xml(z,'xl/worksheets/sheet1.xml')
    result = []
    for i,row in enumerate(sheet.findall('./{*}sheetData/{*}row')):
        values = ['']*len(HEADER)
        for j,c in enumerate(row.findall('{*}c')):
            require(c.find('{*}f') is None,'请将公式转换为文本后导入')
            ref = c.get('r')
            if ref:
                require(re.fullmatch('[A-M][0-9]+',ref),'请只使用模板的 A～M 列')
                j = ord(ref[0])-65
            kind = c.get('t')
            value = c.findtext('{*}v','')
            if kind=='s':
                value = shared[int(value)]
            elif kind=='inlineStr':
                value = strings(c)
            require(len(value)<=2000,'单元格过长')
            values[j] = value
        if not i:
            require(values==HEADER or values==HEADER[:-1]+[''],'表头不匹配，请先从题库导出 Excel 模板')
        elif any(values):
            require(len(result)<1000,'最多导入 1000 题')
            dim,prompt,rule,expected,levels,weight,risk,tags,on,secret,h,a,rubric = values
            require(on in ('是','否',''),'启用列请填写是或否')
            result.append(dict(dim=dim,prompt=prompt,rule=rule or 'exact',expected=expected,
                               levels=levels,rubric=rubric,weight=int(weight or 1),risk=risk or '普通',tags=tags,
                               enabled=on!='否',secret=secret,history=[h,a] if h or a else []))
    return result


def parse(payload):
    try:
        return unpack(payload)
    except ValueError:
        raise
    except Exception:
        raise ValueError('无法读取 Excel，请使用导出的 .xlsx 模板') from None
