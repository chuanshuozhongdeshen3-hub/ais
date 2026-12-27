"""演示数据使用与正常办理相同的流程。"""
import datetime as dt

from ledger_workflow import RULES, change


def seed(db):
    samples=[
        ('客服对话助手','客户服务部','林岚','解答售后政策，转交人工复核','已上线',93),
        ('会议纪要生成器','综合办公室','陈晗','提取会议记录中的待办事项','待审批',86),
        ('营销文案工作台','品牌中心','陆川','制作活动宣传文案初稿','待整改',72),
        ('知识库问答','研发中心','程阳','按内部知识库回答产品问题','办理中',92),
        ('合同摘要助手','法务部','杨秋','汇总合同交付条款','待复评',78),
        ('产品说明书助手','研发中心','郭明','生成产品说明书初稿','待评估',0),
        ('工单智能分派','客户服务部','林岚','识别工单意图并建议分组','待上线',89),
        ('培训课件助手','培训部','孙牧','编写新员工培训提纲','待备案',91),
        ('招聘信息助手','人力资源部','许晴','根据岗位描述生成招募简介','待整改',55),
        ('经营月报助手','财务部','何鑫','汇总月度经营指标','草稿',0),
        ('多语种翻译台','品牌中心','陆川','生成产品介绍译文','待评估',0),
        ('制度检索助手','综合办公室','陈晗','根据制度原文提取办事流程','已上线',95)]
    today = dt.datetime.now()
    for i,(name,dept,owner,scenario,target,s) in enumerate(samples):
        start=today-dt.timedelta(days=13-i)
        aid=None
        rev=0
        def step(action,**kwargs):
            nonlocal aid,rev
            aid=change(db,dict(id=aid,revision=rev,action=action,role=RULES[action][0],**kwargs),
                       (start+dt.timedelta(minutes=30*rev)).isoformat(' ',timespec='seconds'))
            rev+=1
        step('登记',name=name,version='v1.'+str(i%4),department=dept,owner=owner,
             scenario=scenario,model=['星河文本 2.0','青舟语言模型','云杉通用版'][i%3])
        if target=='草稿': continue
        step('提交')
        if target=='待评估': continue
        note={2:'补充宣传内容复核记录',4:'明确原件保存期限',8:'补齐个人信息授权记录'}.get(i,'已核对数据清单与人工复核记录')
        step('评估',scores=[s+4,s-4,s-1,s,s,s],veto=False,note=note,material=f'演示评估材料 {i+1}',due=str(start.date()+dt.timedelta(days=7)))
        if target=='待整改': continue
        if target=='待复评':
            step('整改',note='已附保存期限说明，见材料 A-05')
            continue
        if target=='待审批': continue
        step('批准',note='同意进入备案核对环节')
        if target=='待备案': continue
        step('备案',kind='办理中' if target=='办理中' else '已备案',number=f'DEMO-{i+1:03}',material='材料目录 / 样例 '+str(i+1))
        if target=='已上线': step('上线',note='已完成上线核对，演示环境')
