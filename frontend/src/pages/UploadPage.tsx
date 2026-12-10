import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { FiLoader, FiUploadCloud, FiX } from 'react-icons/fi'
import { Button } from '../components/ui/Button'
import { projectService } from '../services/projectService'
import { benchmarkService } from '../services/benchmarkService'

const maxBytes = 15 * 1024 * 1024
const accepted = ['image/png', 'image/jpeg', 'image/webp']
const reconstructionModels = ['Wonder3D', 'TripoSR', 'Stable Fast 3D', 'Hunyuan3D']
export default function UploadPage() {
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState(0)
  const [dragging, setDragging] = useState(false)
  const [modelId, setModelId] = useState('auto')
  const [imagePreview, setImagePreview] = useState('')
  const [modelAvailability, setModelAvailability] = useState<Record<string, { available: boolean; reason: string }>>({})
  const input = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()
  useEffect(() => {
    benchmarkService.getModels()
      .then((report) => setModelAvailability(Object.fromEntries(
        report.models.map((model) => [model.model_id, {
          available: model.available,
          reason: model.reason,
        }]),
      )))
      .catch(() => setModelAvailability({}))
  }, [])
  useEffect(() => {
    if (!file) {
      setImagePreview('')
      return
    }
    const previewUrl = URL.createObjectURL(file)
    setImagePreview(previewUrl)
    return () => URL.revokeObjectURL(previewUrl)
  }, [file])
  function selectFile(next?: File) {
    setError('')
    if (!next) return
    if (!accepted.includes(next.type)) return setError('Choose a PNG, JPG, or WebP image.')
    if (next.size > maxBytes) return setError('Image must be 15 MB or smaller.')
    setFile(next)
  }
  async function upload() {
    if (!file) return
    setBusy(true); setError('')
    try {
      const result = await projectService.upload(file, setProgress, modelId === 'auto' ? undefined : modelId)
      const id = result.project_id || result.id || result.project?.id
      if (!id) throw new Error('The upload succeeded but the response did not include a project ID.')
      const jobId = result.job_id ? `&job_id=${encodeURIComponent(result.job_id)}` : ''
      navigate(`/processing?project_id=${encodeURIComponent(id)}${jobId}`)
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Upload failed.') }
    finally { setBusy(false) }
  }
  return <div className="mx-auto max-w-3xl"><p className="text-sm font-medium text-indigo-600">New project</p><h1 className="mt-1 text-3xl font-semibold">Upload an image</h1><p className="mt-2 text-muted-foreground">Start a reconstruction with one clear image of your object.</p>
    <div onDragOver={(event) => { event.preventDefault(); setDragging(true) }} onDragLeave={() => setDragging(false)} onDrop={(event) => { event.preventDefault(); setDragging(false); selectFile(event.dataTransfer.files[0]) }} className={`mt-8 rounded-2xl border-2 border-dashed p-8 text-center transition-colors sm:p-14 ${dragging ? 'border-primary bg-indigo-50' : 'border-border bg-card'}`}>
      {file ? <div className="mx-auto max-w-md"><img src={imagePreview} alt={`Preview of ${file.name}`} className="mx-auto max-h-72 max-w-full rounded-xl object-contain" /><p className="mt-4 truncate font-medium">{file.name}</p><p className="mt-1 text-sm text-muted-foreground">{(file.size / 1024 / 1024).toFixed(2)} MB · {file.type}</p><button onClick={() => { setFile(null); if (input.current) input.current.value = '' }} className="mt-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"><FiX /> Remove image</button></div> : <><FiUploadCloud className="mx-auto h-10 w-10 text-indigo-500" /><h2 className="mt-4 text-lg font-semibold">Drop your image here</h2><p className="mt-1 text-sm text-muted-foreground">PNG, JPG, or WebP · up to 15 MB</p><Button className="mt-5" variant="outline" onClick={() => input.current?.click()}>Browse files</Button></>}
      <input ref={input} type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={(event) => selectFile(event.target.files?.[0])} />
    </div>
    {error && <p role="alert" className="mt-4 rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p>}
    {busy && <div className="mt-5" role="status"><div className="mb-1 flex justify-between text-xs text-muted-foreground"><span>Upload progress</span><span>{progress}%</span></div><div className="h-2 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full bg-primary transition-[width]" style={{ width: `${progress}%` }} /></div></div>}
    <section className="mt-5 rounded-xl border border-border bg-card p-5">
      <label htmlFor="reconstruction-model" className="block text-sm font-medium">Reconstruction model</label>
      <p className="mt-1 text-sm text-muted-foreground">Choose a model or let the pipeline select the highest-scoring available option for your image.</p>
      <select id="reconstruction-model" value={modelId} onChange={(event) => setModelId(event.target.value)} disabled={busy} className="mt-3 h-10 w-full rounded-md border border-border bg-background px-3 text-sm sm:max-w-md">
        <option value="auto">Automatically select (recommended)</option>
        {reconstructionModels.map((model) => {
          const availability = modelAvailability[model]
          return (
            <option key={model} value={model} disabled={availability ? !availability.available : false}>
              {model}{availability && !availability.available ? ` — unavailable: ${availability.reason}` : ''}
            </option>
          )
        })}
      </select>
      {modelId !== 'auto' && <p className="mt-2 text-xs text-muted-foreground">The selected model must be installed and supported by this machine’s current runtime.</p>}
      {modelId !== 'auto' && modelAvailability[modelId] && !modelAvailability[modelId].available && (
        <p className="mt-2 text-xs text-red-600">
          This model is currently unavailable: {modelAvailability[modelId].reason}. Automatic selection or a runnable model is recommended.
        </p>
      )}
    </section>
    <div className="mt-5 flex justify-end"><Button onClick={upload} disabled={!file || busy}>{busy && <FiLoader className="animate-spin" />}{busy ? 'Uploading…' : 'Upload and continue'}</Button></div>
  </div>
}
