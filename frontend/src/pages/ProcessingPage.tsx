import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { FiCheckCircle, FiClock, FiLoader, FiXCircle } from 'react-icons/fi'
import { projectService } from '../services/projectService'
import { Button } from '../components/ui/Button'

export default function ProcessingPage() {
  const [params] = useSearchParams()
  const id = params.get('project_id') || ''
  const jobId = params.get('job_id') || ''
  const [status, setStatus] = useState(id ? 'Queued' : 'No project ID was provided.')
  const [error, setError] = useState('')
  const [elapsedSeconds, setElapsedSeconds] = useState(0)

  useEffect(() => {
    const terminal = ['completed', 'failed'].includes(status.toLowerCase())
    if (terminal) return
    const timer = window.setInterval(() => setElapsedSeconds((value) => value + 1), 1000)
    return () => window.clearInterval(timer)
  }, [status])

  useEffect(() => {
    if (!id) return
    let active = true
    let timer: number | undefined
    const poll = async () => {
      try {
        if (jobId) {
          const job = await projectService.getJob(jobId)
          if (!active) return
          setStatus(job.status)
          if (job.status.toLowerCase() === 'failed') {
            setError(job.error || 'The AI or mesh service could not finish this project. Check logs in logs/.')
            return
          }
          if (job.status.toLowerCase() === 'completed') return
        } else {
          const project = await projectService.get(id)
          if (!active) return
          setStatus(project.status || 'Processing')
          if (project.status?.toLowerCase() === 'completed' || project.status?.toLowerCase() === 'failed') return
        }
        timer = window.setTimeout(poll, 2500)
      } catch (cause) {
        if (!active) return
        setError(cause instanceof Error ? cause.message : 'Could not load project status.')
        timer = window.setTimeout(poll, 5000)
      }
    }
    void poll()
    return () => { active = false; if (timer) window.clearTimeout(timer) }
  }, [id, jobId])

  const normalized = status.toLowerCase()
  const complete = normalized === 'completed'
  const failed = normalized === 'failed'
  const busy = !complete && !failed
  const elapsedText = `${String(Math.floor(elapsedSeconds / 60)).padStart(2, '0')}:${String(elapsedSeconds % 60).padStart(2, '0')}`
  return <div className="mx-auto max-w-3xl"><p className="text-sm font-medium text-indigo-600">Project {id || '—'}</p><h1 className="mt-1 text-3xl font-semibold">{complete ? 'Mesh ready' : failed ? 'Generation failed' : 'Creating your mesh'}</h1><p className="mt-2 text-muted-foreground">The AI pipeline selects an available catalog model, creates a mesh, and sends it to the mesh service for review and optimization.</p><section className="mt-8 rounded-xl border border-border bg-card p-6"><div className="flex items-center gap-3">{complete ? <FiCheckCircle className="h-5 w-5 text-emerald-600" /> : failed ? <FiXCircle className="h-5 w-5 text-red-600" /> : <FiLoader className="h-5 w-5 animate-spin text-indigo-600" />}<div><h2 className="font-semibold">{status}</h2><p className="mt-1 flex items-center gap-1 text-xs text-muted-foreground"><FiClock /> Model inference can take several minutes, especially on the first run.</p></div></div>{busy && <div className="mt-5 rounded-lg bg-muted p-4"><p className="text-xs text-muted-foreground">Elapsed reconstruction time</p><p className="mt-1 font-mono text-2xl font-semibold">{elapsedText}</p></div>}<p className="mt-4 text-xs text-muted-foreground">No reliable completion percentage is shown because model startup, checkpoint loading, rendering, and mesh repair have no known duration.</p>{error && <p role="alert" className="mt-5 break-words rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p>}{complete && <p className="mt-5 text-sm text-muted-foreground">Your mesh and run reports are saved under <code>storage/projects/{id}/ai/</code>.</p>}{complete && <p className="mt-2 text-sm text-muted-foreground">Completed in <strong>{elapsedText}</strong>.</p>}{complete && <Link to={`/results/${encodeURIComponent(id)}`}><Button className="mt-5">View generated mesh</Button></Link>}{failed && <Link to={`/results/${encodeURIComponent(id)}`}><Button className="mt-5" variant="outline">View project details</Button></Link>}{busy && <p className="mt-5 text-sm text-muted-foreground">Keep this page open; it updates automatically.</p>}</section></div>
}
