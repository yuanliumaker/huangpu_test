import React from 'react'

export default function TaskCard({ task, latestRun, onRun, busy }) {
  const statusClass = latestRun ? `dot-${latestRun.status}` : 'dot-none'
  const statusText = latestRun
    ? { passed: '通过', failed: '失败', error: '异常' }[latestRun.status] || latestRun.status
    : '未运行'
  return (
    <div className="task-card">
      <div className="task-head">
        <span className={`dot ${statusClass}`} />
        <div>
          <div className="task-title">{task.title}</div>
          <div className="task-meta">
            <span className="tag">{task.category}</span>
            <span className="tag">{task.difficulty}</span>
            <span className="task-source">{task.source}</span>
          </div>
        </div>
        <div className="task-status">{statusText}</div>
      </div>
      <p className="task-instruction">{task.instruction}</p>
      <div className="task-actions">
        <button className="btn primary" disabled={busy} onClick={() => onRun(task.name, 'llm')}>
          运行 LLM 智能体
        </button>
        <button className="btn" disabled={busy} onClick={() => onRun(task.name, 'scripted')}>
          运行基线 (oracle)
        </button>
      </div>
    </div>
  )
}
