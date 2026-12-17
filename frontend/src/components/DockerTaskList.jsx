import React from 'react'

const STATUS_TEXT = { passed: '通过', failed: '失败', error: '异常' }

export default function DockerTaskList({ tasks, runs, running, onView }) {
  // Latest finished run per task (by run_id ordering).
  const latestByTask = {}
  for (const r of runs) {
    const prev = latestByTask[r.task]
    if (!prev || r.run_id > prev.run_id) latestByTask[r.task] = r
  }
  // Currently in-progress run per task.
  const runningByTask = {}
  for (const r of running) runningByTask[r.task] = r

  return (
    <div className="docker-list">
      {tasks.map((t) => {
        const live = runningByTask[t.name]
        const done = latestByTask[t.name]
        let dot = 'dot-none'
        let text = '未运行'
        let tone = ''
        if (live) {
          dot = 'dot-running'
          text = `运行中 · ${live.steps} 步`
          tone = 's-running'
        } else if (done) {
          dot = `dot-${done.status}`
          text = STATUS_TEXT[done.status] || done.status
          tone = `s-${done.status}`
        } else if (t.gpu) {
          text = 'GPU 跳过'
        }
        const runId = (live && live.run_id) || (done && done.run_id)
        return (
          <div
            key={t.name}
            className={`docker-item ${runId ? 'clickable' : ''}`}
            onClick={() => runId && onView(runId)}
            title={t.title}
          >
            <span className={`dot ${dot}`} />
            <span className="docker-name">{t.name}</span>
            {t.gpu && <span className="tag gpu-tag">GPU</span>}
            <span className="tag">{t.difficulty}</span>
            <span className={`docker-status ${tone}`}>{text}</span>
          </div>
        )
      })}
    </div>
  )
}
