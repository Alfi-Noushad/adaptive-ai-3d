import { useEffect, useState } from 'react'
import { FiBarChart2, FiDownload, FiPlay } from 'react-icons/fi'
import { Button } from '../components/ui/Button'
import { Card, CardContent } from '../components/ui/Card'
import { benchmarkService } from '../services/benchmarkService'
import type { BenchmarkMetricSummary, BenchmarkReport } from '../types/api'

function formatMetric(metric: BenchmarkMetricSummary | undefined, digits = 4) {
  if (!metric || metric.mean == null) return 'No measured values'
  const ci = metric.ci95_low == null
    ? ''
    : `  (95% CI ${metric.ci95_low.toFixed(digits)}–${metric.ci95_high?.toFixed(digits)})`
  return `${metric.mean.toFixed(digits)}${ci}`
}

export default function BenchmarkPage() {
  const [manifestPath, setManifestPath] = useState('benchmark-manifest.json')
  const [repeats, setRepeats] = useState(1)
  const [seed, setSeed] = useState(42)
  const [report, setReport] = useState<BenchmarkReport | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [status, setStatus] = useState({
    status: 'idle',
    phase: 'idle',
    completed: 0,
    total: 0,
    percent: 0,
    message: 'No benchmark run started',
  })
  const [predictedMesh, setPredictedMesh] = useState<File | null>(null)
  const [referenceMesh, setReferenceMesh] = useState<File | null>(null)
  const [pairResult, setPairResult] = useState<Record<string, unknown> | null>(null)
  const [comparing, setComparing] = useState(false)

  useEffect(() => {
    benchmarkService.getReport().then(setReport).catch(() => undefined)
  }, [])

  useEffect(() => {
    let active = true
    let timer: number | undefined
    async function pollStatus() {
      try {
        const next = await benchmarkService.getStatus()
        if (!active) return
        setStatus(next)
        if (next.status === 'running') timer = window.setTimeout(pollStatus, 1000)
      } catch {
        if (active) timer = window.setTimeout(pollStatus, 3000)
      }
    }
    void pollStatus()
    return () => {
      active = false
      if (timer) window.clearTimeout(timer)
    }
  }, [])

  async function runBenchmark() {
    setLoading(true)
    setError('')
    setStatus({
      status: 'running',
      phase: 'starting',
      completed: 0,
      total: 0,
      percent: 0,
      message: 'Starting benchmark run',
    })
    const statusTimer = window.setInterval(() => {
      benchmarkService.getStatus().then(setStatus).catch(() => undefined)
    }, 1000)
    try {
      const result = await benchmarkService.run(manifestPath, repeats, seed)
      setReport(result.report)
      setStatus(await benchmarkService.getStatus())
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The benchmark run failed.')
    } finally {
      window.clearInterval(statusTimer)
      setLoading(false)
    }
  }

  async function compareMeshes() {
    if (!predictedMesh) return
    setComparing(true)
    setError('')
    try {
      setPairResult(await benchmarkService.compareMeshes(predictedMesh, referenceMesh || undefined))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Mesh comparison failed.')
    } finally {
      setComparing(false)
    }
  }

  function downloadReport() {
    if (!report) return
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' }))
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = 'benchmark-report.json'
    anchor.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-indigo-600">Development research tools</p>
          <h1 className="mt-1 text-3xl font-semibold">Benchmarking</h1>
          <p className="mt-2 text-muted-foreground">Run controlled candidate-model comparisons and train a measured ridge router.</p>
        </div>
        {report && <Button variant="outline" onClick={downloadReport}><FiDownload /> Export JSON</Button>}
      </div>

      <Card>
        <CardContent className="grid gap-4 p-6 md:grid-cols-[1fr_120px_120px_auto] md:items-end">
          <label className="block text-sm font-medium">
            Manifest path
            <input
              value={manifestPath}
              onChange={(event) => setManifestPath(event.target.value)}
              className="mt-2 h-10 w-full rounded-md border border-border bg-background px-3"
              placeholder="benchmark-manifest.json"
            />
          </label>
          <label className="block text-sm font-medium">
            Repeats
            <input
              type="number"
              min={1}
              max={10}
              value={repeats}
              onChange={(event) => setRepeats(Number(event.target.value))}
              className="mt-2 h-10 w-full rounded-md border border-border bg-background px-3"
            />
          </label>
          <label className="block text-sm font-medium">
            Split seed
            <input
              type="number"
              min={0}
              value={seed}
              onChange={(event) => setSeed(Number(event.target.value))}
              className="mt-2 h-10 w-full rounded-md border border-border bg-background px-3"
            />
          </label>
          <Button onClick={runBenchmark} disabled={loading || !manifestPath.trim()}>
            <FiPlay /> {loading ? 'Running…' : 'Run benchmark'}
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="p-5">
          <div className="mb-3 flex items-center justify-between gap-3">
            <div>
              <h2 className="font-semibold">Live run progress</h2>
              <p className="mt-1 text-sm text-muted-foreground">{status.message}</p>
            </div>
            <strong className="text-sm">{status.percent}%</strong>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-muted">
            <div className="h-full rounded-full bg-primary transition-[width]" style={{ width: `${status.percent}%` }} />
          </div>
          <p className="mt-2 text-xs text-muted-foreground">
            {status.completed} of {status.total || '—'} work units · {status.phase}
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="grid gap-4 p-6 md:grid-cols-2">
          <div>
            <h2 className="font-semibold">Compare two meshes</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Upload a generated/predicted mesh and optionally a reference mesh. Reference geometry enables Chamfer, F-score, and IoU.
            </p>
            <label className="mt-4 block text-sm font-medium">Predicted/generated mesh
              <input
                type="file"
                accept=".glb,.gltf,.obj,.ply,.stl"
                className="mt-2 block w-full text-sm"
                onChange={(event) => setPredictedMesh(event.target.files?.[0] || null)}
              />
            </label>
            <label className="mt-4 block text-sm font-medium">Reference mesh (optional)
              <input
                type="file"
                accept=".glb,.gltf,.obj,.ply,.stl"
                className="mt-2 block w-full text-sm"
                onChange={(event) => setReferenceMesh(event.target.files?.[0] || null)}
              />
            </label>
            <Button className="mt-5" onClick={compareMeshes} disabled={!predictedMesh || comparing}>
              {comparing ? 'Comparing…' : 'Analyze meshes'}
            </Button>
          </div>
          <div className="rounded-lg bg-muted p-4">
            {pairResult ? (
              <pre className="max-h-96 overflow-auto text-xs">{JSON.stringify(pairResult, null, 2)}</pre>
            ) : (
              <p className="text-sm text-muted-foreground">
                Available without a reference: vertex/face count, bounds, surface area, watertightness, defects,
                topology, runtime-independent mesh quality, and repair suitability.
              </p>
            )}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="p-5">
          <h2 className="font-semibold">Manifest format</h2>
          <pre className="mt-3 overflow-x-auto rounded-lg bg-muted p-4 text-xs">{`[
  {
    "object_id": "chair_001",
    "split": "ignored",
    "category": "furniture",
    "image": "dataset/images/chair_001.jpg",
    "reference": "dataset/reference/chair_001.obj",
    "models": ["TripoSR", "Stable Fast 3D"]
  }
]`}</pre>
          <p className="mt-3 text-xs text-muted-foreground">
            Object-level train/validation/test splits are generated automatically. The <code>split</code> field is not trusted:
            object identity determines membership. Paths can be relative to the manifest.
          </p>
        </CardContent>
      </Card>

      {error && <p role="alert" className="rounded-lg bg-red-50 p-4 text-sm text-red-700">{error}</p>}

      {report && (
        <>
          <div className="grid gap-4 sm:grid-cols-4">
            {[
              ['Status', report.status],
              ['Measured runs', report.record_count],
              ['Failures', report.failure_count],
              ['Training samples', report.learned_router.training_samples],
            ].map(([label, value]) => (
              <Card key={label}><CardContent className="p-5"><p className="text-sm text-muted-foreground">{label}</p><p className="mt-2 text-2xl font-semibold">{value}</p></CardContent></Card>
            ))}
          </div>

          <Card>
            <CardContent className="p-6">
              <div className="mb-5 flex items-center gap-2"><FiBarChart2 className="text-indigo-600" /><h2 className="font-semibold">Model comparisons</h2></div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-border text-muted-foreground">
                      <th className="py-3 pr-4">Model</th>
                      <th className="py-3 pr-4">Chamfer ↓</th>
                      <th className="py-3 pr-4">F-score@0.01 ↑</th>
                      <th className="py-3 pr-4">F-score@0.05 ↑</th>
                      <th className="py-3 pr-4">IoU@32 ↑</th>
                      <th className="py-3 pr-4">Time ms ↓</th>
                      <th className="py-3 pr-4">GPU MB ↓</th>
                      <th className="py-3">Failures</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(report.model_comparisons).map(([model, comparison]) => (
                      <tr key={model} className="border-b border-border/70">
                        <td className="py-4 pr-4 font-medium">{model}</td>
                        <td className="py-4 pr-4">{formatMetric(comparison.chamfer_distance)}</td>
                        <td className="py-4 pr-4">{formatMetric(comparison.fscore_001)}</td>
                        <td className="py-4 pr-4">{formatMetric(comparison.fscore_005)}</td>
                        <td className="py-4 pr-4">{formatMetric(comparison.iou_32)}</td>
                        <td className="py-4 pr-4">{formatMetric(comparison.inference_time_ms, 1)}</td>
                        <td className="py-4 pr-4">{formatMetric(comparison.gpu_memory_mb, 1)}</td>
                        <td className="py-4">{comparison.failures}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {Object.keys(report.model_comparisons).length === 0 && (
                <p className="py-8 text-center text-sm text-muted-foreground">No successful model runs were measured.</p>
              )}
            </CardContent>
          </Card>

          <div className="grid gap-4 md:grid-cols-2">
            <Card><CardContent className="p-5">
              <h2 className="font-semibold">Dataset split</h2>
              <div className="mt-3 grid grid-cols-3 gap-3 text-sm">
                {Object.entries(report.split_counts).map(([name, count]) => <div key={name} className="rounded-lg bg-muted p-3"><span className="block text-muted-foreground">{name}</span><strong className="mt-1 block text-lg">{count}</strong></div>)}
              </div>

              {report.policy_test_results && (
                <Card><CardContent className="p-6">
                  <h2 className="font-semibold">Test policy comparison</h2>
                  <div className="mt-4 overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead><tr className="border-b border-border text-muted-foreground">
                        <th className="py-3 pr-4">Policy</th>
                        <th className="py-3 pr-4">Test Chamfer ↓</th>
                        <th className="py-3 pr-4">Test time ms ↓</th>
                        <th className="py-3">Samples</th>
                      </tr></thead>
                      <tbody>{Object.entries(report.policy_test_results).map(([policy, result]) => (
                        <tr key={policy} className="border-b border-border/70">
                          <td className="py-4 pr-4 font-medium">{policy}{result.description ? ' (not deployable)' : ''}</td>
                          <td className="py-4 pr-4">{formatMetric(result.test_chamfer)}</td>
                          <td className="py-4 pr-4">{formatMetric(result.test_inference_time_ms, 1)}</td>
                          <td className="py-4">{result.test_samples}</td>
                        </tr>
                      ))}</tbody>
                    </table>
                  </div>
                </CardContent></Card>
              )}

              {report.pareto && report.pareto.length > 0 && (
                <Card><CardContent className="p-6">
                  <h2 className="font-semibold">Quality–latency Pareto view</h2>
                  <div className="mt-4 grid gap-3 sm:grid-cols-2">
                    {report.pareto.map((item) => (
                      <div key={item.model_id} className="rounded-lg border border-border p-4">
                        <div className="flex items-center justify-between gap-3">
                          <strong>{item.model_id}</strong>
                          <span className={item.pareto_dominated ? 'text-xs text-muted-foreground' : 'text-xs font-medium text-emerald-600'}>
                            {item.pareto_dominated ? 'Dominated' : 'Pareto candidate'}
                          </span>
                        </div>
                        <p className="mt-2 text-xs text-muted-foreground">Chamfer: {item.chamfer_distance.toFixed(4)} · Time: {item.inference_time_ms.toFixed(1)} ms</p>
                      </div>
                    ))}
                  </div>
                </CardContent></Card>
              )}
            </CardContent></Card>
            <Card><CardContent className="p-5">
              <h2 className="font-semibold">Learned routing</h2>
              <p className="mt-2 text-sm text-muted-foreground">
                {report.learned_router.trained_models.length
                  ? `Ridge router trained for ${report.learned_router.trained_models.join(', ')} from held-out training records.`
                  : 'No successful training records were available.'}
              </p>
            </CardContent></Card>
          </div>

          {report.failures.length > 0 && (
            <Card><CardContent className="p-5">
              <h2 className="font-semibold">Failures</h2>
              <div className="mt-3 space-y-2">
                {report.failures.slice(0, 20).map((failure, index) => (
                  <p key={index} className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
                    {String(failure.model_id)} · {String(failure.object_id)} · {String(failure.error)}
                  </p>
                ))}
              </div>
            </CardContent></Card>
          )}
        </>
      )}
    </div>
  )
}
