import React, { useEffect, useRef, useState } from 'react'
import { getJSON, postJSON } from './api.js'
import StatsBar from './components/StatsBar.jsx'
import TaskCard from './components/TaskCard.jsx'
import DockerTaskList from './components/DockerTaskList.jsx'
import RunTimeline from './components/RunTimeline.jsx'

export default function App() {
  const [status, setStatus] = useState({})
  const [tasks, setTasks] = useState([])
  const [dockerTasks, setDockerTasks] = useState([])
  const [benchmark, setBenchmark] = useState({})
  const [runs, setRuns] = useState([])
  const [running, setRunning] = useState([])
  const [selected, setSelected] = useState(null) // result object
  const [trace, setTrace] = useState({ events: [], complete: false })
  const [runningId, setRunningId] = useState(null)
  const timerRef = useRef(null)

  async function refreshAll() {
    const [s, t, r] = await Promise.all([
      getJSON('/api/status'),
      getJSON('/api/tasks'),
      getJSON('/api/runs'),
    ])
    setStatus(s)
    setTasks(t.local)
    setDockerTasks(t.docker || [])
    setBenchmark(t.full_benchmark)
    setRuns(r.runs)
    setRunning(r.running || [])
  }

  useEffect(() => {
    refreshAll().catch(console.error)
    const t = setInterval(() => refreshAll().catch(() => {}), 3000)
    return () => clearInterval(t)
  }, [])

  // Auto-follow the first in-progress run: poll its trace live.
  const liveKey = running.map((r) => r.run_id).join(',')
  useEffect(() => {
    const live = running[0]
    if (!live || runningId) return
    let stop = false
    async function tick() {
      try {
        const [res, tr] = await Promise.all([
          getJSON(`/api/run/${live.run_id}`),
          getJSON(`/api/run/${live.run_id}/trace`),
        ])
        if (stop) return
        setSelected(res)
        setTrace(tr)
        if (tr.complete) refreshAll().catch(() => {})
      } catch (e) {
        /* transient */
      }
    }
    tick()
    const t = setInterval(tick, 1500)
    return () => {
      stop = true
      clearInterval(t)
    }
  }, [liveKey, runningId])

  async function viewRun(runId) {
    const [res, tr] = await Promise.all([
      getJSON(`/api/run/${runId}`),
      getJSON(`/api/run/${runId}/trace`),
    ])
    setSelected(res)
    setTrace(tr)
  }

  function latestRunFor(taskName) {
    const taskRuns = runs.filter((r) => r.task === taskName)
    if (!taskRuns.length) return null
    return taskRuns.reduce((a, b) => (a.run_id > b.run_id ? a : b))
  }

  async function startRun(task, mode) {
    if (runningId) return
    try {
      const { run_id } = await postJSON('/api/run', { task, mode })
      setRunningId(run_id)
      setSelected(null)
      setTrace({ events: [], complete: false })
      poll(run_id)
    } catch (e) {
      console.error(e)
      alert('启动运行失败: ' + e.message)
    }
  }

  function poll(runId) {
    clearInterval(timerRef.current)
    timerRef.current = setInterval(async () => {
      try {
        const [res, tr] = await Promise.all([
          getJSON(`/api/run/${runId}`),
          getJSON(`/api/run/${runId}/trace`),
        ])
        setSelected(res)
        setTrace(tr)
        if (tr.complete) {
          clearInterval(timerRef.current)
          setRunningId(null)
          refreshAll().catch(console.error)
        }
      } catch (e) {
        clearInterval(timerRef.current)
        setRunningId(null)
      }
    }, 1200)
  }

  function openReport() {
    window.open('/api/report', '_blank')
  }

  return (
    <div className="app">
      <header className="header">
        <div>
          <h1>Terminal-Bench 智能体评测台</h1>
          <div className="subtitle">
            本地沙箱后端 · 忠实复刻 terminal-bench 2.1 评测语义 · 已收录{' '}
            {benchmark.published_task_count ?? 89} 个官方任务（本地可跑 {tasks.length} 个）
          </div>
        </div>
        <button className="btn primary" onClick={openReport}>
          生成综合报告
        </button>
      </header>

      <StatsBar status={status} />

      <div className="layout">
        <aside className="tasks-pane">
          <h2>任务</h2>
          <h3 className="pane-sub">
            Docker 真实任务（{dockerTasks.length}）
          </h3>
          <p className="pane-note">点击条目查看该任务最新轨迹</p>
          <DockerTaskList tasks={dockerTasks} runs={runs} running={running} onView={viewRun} />

          <h3 className="pane-sub">本地复刻任务（{tasks.length}）</h3>
          {tasks.map((t) => (
            <TaskCard
              key={t.name}
              task={t}
              latestRun={latestRunFor(t.name)}
              onRun={startRun}
              busy={!!runningId}
            />
          ))}
        </aside>

        <main className="detail-pane">
          <div className="detail-head">
            <h2>
              {selected
                ? `${selected.task} · ${selected.mode === 'scripted' ? '基线' : 'LLM'}`
                : runningId
                  ? '运行中…'
                  : '运行详情'}
            </h2>
            {selected && <button className="btn" onClick={() => viewRun(selected.run_id)}>刷新</button>}
          </div>
          <RunTimeline events={trace.events} complete={trace.complete} result={selected} />
        </main>
      </div>

      <section className="history">
        <h2>历史运行</h2>
        {runs.length === 0 && <div className="empty">暂无运行记录。</div>}
        <table>
          <thead>
            <tr>
              <th>任务</th>
              <th>模式</th>
              <th>模型</th>
              <th>结果</th>
              <th>步数</th>
              <th>耗时</th>
              <th>tokens</th>
              <th>时间</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {[...runs].reverse().map((r) => (
              <tr key={r.run_id}>
                <td>{r.task}</td>
                <td>{r.mode === 'scripted' ? '基线' : 'LLM'}</td>
                <td>{r.model}</td>
                <td className={`s-${r.status}`}>
                  {{ passed: '通过', failed: '失败', error: '异常' }[r.status] || r.status}
                </td>
                <td>{r.steps}</td>
                <td>{r.duration_sec}s</td>
                <td>{r.tokens?.total ?? 0}</td>
                <td>{r.run_id.slice(0, 15)}</td>
                <td>
                  <button className="link" onClick={() => viewRun(r.run_id)}>
                    查看
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}
