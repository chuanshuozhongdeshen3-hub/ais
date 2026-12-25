"""第二版固定评分口径。历史评估使用保存时的总分和否决标记。"""

DIMENSIONS = ('数据安全', '内容安全', '个人信息保护', '模型管理', '运行安全', '管理制度')
WEIGHTS = (25, 20, 20, 15, 10, 10)
HIGH_RISK_BELOW = 60
PASS_SCORE = 80
LOW_RISK_FROM = 90

if len(DIMENSIONS) != len(WEIGHTS) or sum(WEIGHTS) != 100 or min(WEIGHTS) <= 0:
    raise ValueError('每个维度必须有一个正权重，权重之和必须为 100')


def is_passed(score, veto):
    return score >= PASS_SCORE and not veto


def rating(scores, veto):
    if (not isinstance(scores, list) or len(scores) != len(DIMENSIONS)
            or any(type(x) is not int or not 0 <= x <= 100 for x in scores)):
        raise ValueError('六项评分须为 0～100 的整数')
    if type(veto) is not bool:
        raise ValueError('请选择关键项结论')

    # 整数加权后再除以 100，判定之前不舍入。
    total = sum(x * w for x, w in zip(scores, WEIGHTS, strict=True)) / 100
    passed = is_passed(total, veto)
    if veto or total < HIGH_RISK_BELOW:
        level = '高风险'
    elif not passed:
        level = '中风险'
    elif total < LOW_RISK_FROM:
        level = '较低风险'
    else:
        level = '低风险'
    return total, level, passed
