import React, { useState } from 'react'

function Output({ text }) {
  const [open, setOpen] = useState(false)
  if (!text) return null
  const long = text.length > 600
  return (
    <pre className="output">
      {long && !open ? text.slice(0, 600) : text}
      {long && (
        <button className="link" onClick={() => setOpen(!open)}>
          {open ? '收起' : `…展开 (${text.length} 字符)`}
        </button>
      )}
    </pre>
  )
}

// Flatten a trace event list into a friendly sequence of {kind, ...} items.
function flatten(events) {
  const out = []
  let current = null
  for (const e of events) {
    switch (e.type) {
      case 'step_start':
        current = { kind: 'step', step: e.step }
        out.push(current)
        break
      case 'thought':
        if (current && current.step === e.step) current.thought = e.text
        else out.push({ kind: 'thought', step: e.step, text: e.text })
        break
      case 'action':
        if (e.action_type === 'finish') {
          out.push({ kind: 'finish', step: e.step, summary: e.summary })
        } else if (current && current.step === e.step) {
          current.command = e.command
        } else {
          out.push({ kind: 'command', step: e.step, command: e.command })
        }
        break
      case 'observation':
        if (current && current.step === e.step) {
          current.exit_code = e.exit_code
          current.stdout = e.stdout
          current.stderr = e.stderr
        } else {
          out.push({
            kind: 'command',
            step: e.step,
            command: e.command,
            exit_code: e.exit_code,
            stdout: e.stdout,
            stderr: e.stderr,
          })
        }
        break
      case 'verification':
        out.push({ kind: 'verify', reward: e.reward, message: e.message })
        break
      default:
        break
    }
  }
  return out
}

export default function RunTimeline({ events, complete, result }) {
  const items = flatten(events)
  return (
    <div className="timeline">
      {result && (
        <div className={`verdict ${result.passed ? 'pass' : 'fail'}`}>
          <div className="verdict-badge">{result.passed ? '✓ 通过' : result.status === 'error' ? '⚠ 异常' : '✗ 失败'}</div>
          <div className="verdict-meta">
            {result.steps} 步 · {result.duration_sec}s · {(result.tokens?.total ?? 0)} tokens
          </div>
        </div>
      )}

      {!complete && <div className="live">运行中…</div>}

      {items.length === 0 && <div className="empty">暂无轨迹。点击左侧任务开始运行。</div>}

      {items.map((it, i) => {
        if (it.kind === 'step') {
          return (
            <div className="step" key={i}>
              <div className="step-num">步骤 {it.step}</div>
              {it.thought && <div className="thought">{it.thought}</div>}
              {it.command && (
                <>
                  <pre className="cmd">$ {it.command}</pre>
                  <Output text={it.stdout || it.stderr} />
                  <div className="exit">exit {it.exit_code ?? '—'}</div>
                </>
              )}
            </div>
          )
        }
        if (it.kind === 'finish') {
          return (
            <div className="step finish" key={i}>
              <div className="step-num">完成</div>
              <div className="thought">{it.summary}</div>
            </div>
          )
        }
        if (it.kind === 'verify') {
          return (
            <div className="step verify" key={i}>
              <div className="step-num">校验</div>
              <div className="thought">{it.message}</div>
            </div>
          )
        }
        return null
      })}
    </div>
  )
}
