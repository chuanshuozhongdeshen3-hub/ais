// 一个快照只建立一次索引。界面和导出共用同一批筛选记录。
const Ledger = (() => {
  function permissions({rules, user}) {
    const can = action => rules[action]?.[0] === user.role
    const pages = [0, 1]
    if (can('登记') || can('评估')) pages.push(8)
    pages.push(9)
    if (can('评估')) pages.push(2)
    if (can('整改')) pages.push(3)
    if (can('批准') || can('退回')) pages.push(4)
    if (can('备案')) pages.push(5)
    if (can('上线')) pages.push(10)
    pages.push(6, 7)
    return {can, pages, actions: Object.keys(rules).filter(can)}
  }

  function history(rows) {
    const byApp = new Map()
    for (const row of rows) {
      if (!byApp.has(row.app_id)) byApp.set(row.app_id, [])
      byApp.get(row.app_id).push(row)
    }
    for (const group of byApp.values()) group.sort((a, b) => b.id - a.id)
    return byApp
  }

  function build(data) {
    const reviews = history(data.reviews)
    const issues = history(data.issues)
    const events = history(data.events)
    const files = new Map(data.materials.map(f => [f.event_id, f]))
    const filings = new Map(data.filings.map(f => [f.app_id, f]))
    const groups = new Map()
    const entries = new Map()
    const assessed = []
    for (const app of data.apps) {
      const allReviews = reviews.get(app.id) || []
      const review = allReviews[0]
      const issue = issues.get(app.id)?.[0]
      const filing = filings.get(app.id)
      const timeline = events.get(app.id) || []
      const late = ['待备案','办理中','待上线'].includes(app.status)
      const actions = Object.keys(data.rules).filter(k => data.rules[k][1].includes(app.status) &&
        (!late || (app.release?.blockers?.length ? k === '退回' : k !== '退回')))
      const mine = actions.filter(k => k !== '撤回批准' && data.rules[k][0] === data.user.role)
      const pending = (app.release?.issues||[]).filter(i=>!['已关闭','已排除'].includes(i.state))
      if(pending.some(i=>(i.account||i.assignee)===data.user.name||
           (i.state==='待验收'&&data.user.role==='安全评估员')))mine.push('处理问题')
      const overdue = pending.some(i=>i.due<data.today)||Boolean(issue && !issue.closed && !issue.reply && issue.due < data.today)
      const approvedOrReturned = timeline.some(e => e.action === '批准' || e.action === '退回')
      const code = 'AI-' + String(app.id).padStart(4, '0')
      const keywords = [app.name, code, app.department, app.owner, app.model, app.version, filing?.number]
        .join(' ').toLowerCase()
      entries.set(app.id, {
        app, code, keywords, review, issue, filing, mine, actions, allReviews, timeline,
        overdue, approvedOrReturned
      })

      if (!groups.has(app.department)) groups.set(app.department, {total: 0, reviewed: 0, passed: 0, open: 0})
      const group = groups.get(app.department)
      group.total++
      if (review) {
        assessed.push(review)
        group.reviewed++
        if (review.passed) group.passed++
      }
      if (app.status === '待整改') group.open++
    }
    const versions = [...entries.values()]
    const logs = data.events.map(event => ({...entries.get(event.app_id), event, file: files.get(event.id)}))
    return {entries, versions, logs, files, groups, assessed}
  }

  function inPage(row, page) {
    switch (page) {
      case 2: return row.review || row.app.status === '待评估'
      case 3: return row.issue||row.app.release?.open
      case 4: return row.app.status === '待审批' || row.approvedOrReturned
      case 5: return row.filing || row.app.status === '待备案'
      case 6: return row.review
      case 10: return ['待上线', '已上线'].includes(row.app.status)
      default: return true
    }
  }

  function select(index, {page, department, status, search = ''}) {
    const q = search.trim().toLowerCase()
    const log = page === 7
    return (log ? index.logs : index.versions).filter(row => {
      if (department && row.app.department !== department) return false
      if (!inPage(row, page)) return false
      if (!log && status) {
        if (status === '我的待办') {
          if (!row.mine.length) return false
        } else if (status === '逾期待整改') {
          if (!row.overdue) return false
        } else if (row.app.status !== status) return false
      }
      return row.keywords.includes(q) || (log && row.event.note.toLowerCase().includes(q))
    })
  }

  function csv(rows, log, dims) {
    const header = log
      ? ['应用','版本','执行岗位','账号','操作','结果','时间','说明','附件']
      : ['应用','版本','部门','负责人','使用模型','应用场景','评分','风险','当前状态','最近整改期限',
         '备案结果','备案编号','材料索引','最近更新','当前建议','未结问题','当前高风险','必测未通过','跟进账号',...dims]
    const values = rows.map(({app:a, review:r, issue:i, filing:f, event:e, file}) => log
      ? [a.name,a.version,e.role,e.actor || '样例或旧版',e.action,e.target,e.created,e.note,file?.name]
      : [a.name,a.version,a.department,a.owner,a.model,a.scenario,r?.score,r?.level,a.status,i?.due,
         f?.kind,f?.number,f?.material,a.updated,a.release?.verdict,a.release?.open,a.release?.high,a.release?.missing,
         [...new Set((a.release?.issues||[]).filter(i=>!['已关闭','已排除'].includes(i.state)).map(i=>i.account||i.assignee))].join('、'),...(r ? JSON.parse(r.scores) : Array(dims.length).fill(''))])
    function cell(value) {
      let text = String(value ?? '')
      if (/^\s*[=+\-@]/.test(text)) text = "'" + text
      return '"' + text.replaceAll('"', '""') + '"'
    }
    return [header, ...values].map(row => row.map(cell).join(',')).join('\r\n')
  }

  function percentage(n, total) {
    return total ? (100 * n / total).toFixed(1) + '%' : '—'
  }

  function preview(scores, veto, {weights, passScore}) {
    if (scores.length !== weights.length ||
        !scores.every(x => Number.isInteger(x) && x >= 0 && x <= 100)) return null
    const score = scores.reduce((sum, x, i) => sum + x * weights[i], 0) / 100
    return {score, passed: score >= passScore && !veto}
  }

  return {permissions, build, select, csv, percentage, preview}
})()

if (typeof module !== 'undefined') module.exports = Ledger
