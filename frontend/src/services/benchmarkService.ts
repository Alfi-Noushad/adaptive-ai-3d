import { api, unwrap } from './api'
import type { BenchmarkReport } from '../types/api'

export const benchmarkService = {
  async run(manifestPath: string, repeats = 1, seed = 42) {
    const response = await api.post('/benchmark/run', {
      manifest_path: manifestPath,
      repeats,
      seed,
    })
    return unwrap<{ report: BenchmarkReport; report_path: string; router_path: string }>(response.data)
  },
  async getReport() {
    const response = await api.get('/benchmark/report')
    return unwrap<BenchmarkReport>(response.data)
  },
  async getStatus() {
    const response = await api.get('/benchmark/status')
    return unwrap<{
      status: string
      phase: string
      completed: number
      total: number
      percent: number
      message: string
    }>(response.data)
  },
  async compareMeshes(predicted: File, reference?: File) {
    const form = new FormData()
    form.append('predicted_mesh', predicted)
    if (reference) form.append('reference_mesh', reference)
    const response = await api.post('/benchmark/compare-meshes', form)
    return unwrap<Record<string, unknown>>(response.data)
  },
  async getModels() {
    const response = await api.get('/benchmark/models')
    return unwrap<{
      models: Array<{ model_id: string; available: boolean; reason: string }>
      runnable_model_ids: string[]
    }>(response.data)
  },
}
