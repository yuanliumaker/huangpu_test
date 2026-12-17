import React from 'react'

export default function StatsBar({ status }) {
  const cards = [
    { label: '任务', value: status.n_tasks ?? 0, tone: '' },
    { label: '试次', value: status.total_trials ?? 0, tone: '' },
    { label: '通过', value: status.n_passed ?? 0, tone: 'green' },
    { label: '失败', value: status.n_failed ?? 0, tone: 'red' },
    { label: '异常', value: status.n_error ?? 0, tone: 'amber' },
    {
      label: '准确率',
      value: status.total_trials ? `${Math.round((status.accuracy ?? 0) * 100)}%` : '—',
      tone: 'blue',
    },
  ]
  return (
    <div className="stats">
      {cards.map((c) => (
        <div className="stat" key={c.label}>
          <div className={`stat-value ${c.tone}`}>{c.value}</div>
          <div className="stat-label">{c.label}</div>
        </div>
      ))}
    </div>
  )
}
