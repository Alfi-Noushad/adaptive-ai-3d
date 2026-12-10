export interface ApiEnvelope<T> {
  status: 'success' | 'error'
  message: string
  data: T
  error: string | Record<string, unknown> | null
  timestamp: string
}

export interface ProjectSummary {
  id: string
  name?: string
  status?: string
  created_at?: string
  thumbnail_url?: string
}

export interface BackendProjectSummary {
  id?: string | number
  project_id?: string | number
  name?: string
  title?: string
  status?: string
  created_at?: string
  thumbnail_url?: string
}

export interface ProjectReport {
  full_report?: ProjectReport
  project?: ProjectSummary
  original_image_url?: string
  mesh_url?: string
  optimized_mesh_url?: string
  ai_evaluation_report?: Record<string, unknown>
  mesh_quality_report?: Record<string, unknown>
  [key: string]: unknown
}

export interface AuthData {
  access_token?: string
  refresh_token?: string
  token_type?: string
  user?: { id: string; name?: string; email: string; role?: string }
}

export interface UploadData {
  project_id?: string | number
  job_id?: string
  id?: string | number
  project?: BackendProjectSummary
}

export interface BenchmarkMetricSummary {
  mean: number | null
  std: number | null
  ci95_low: number | null
  ci95_high: number | null
  n: number
}

export interface BenchmarkModelComparison {
  sample_count: number
  chamfer_distance: BenchmarkMetricSummary
  fscore_001: BenchmarkMetricSummary
  fscore_005: BenchmarkMetricSummary
  iou_32: BenchmarkMetricSummary
  inference_time_ms: BenchmarkMetricSummary
  memory_mb: BenchmarkMetricSummary
  gpu_memory_mb: BenchmarkMetricSummary
  failures: number
}

export interface BenchmarkReport {
  status: string
  seed: number
  split_counts: Record<string, number>
  record_count: number
  failure_count: number
  model_comparisons: Record<string, BenchmarkModelComparison>
  policy_comparisons: Record<string, Record<string, string | number>>
  learned_router: { trained_models: string[]; training_samples: number; ridge_lambda?: number }
  records: Array<Record<string, unknown>>
  failures: Array<Record<string, unknown>>
  policy_test_results?: Record<string, {
    test_chamfer: BenchmarkMetricSummary
    test_inference_time_ms: BenchmarkMetricSummary
    test_samples: number
    description?: string
  }>
  pareto?: Array<{
    model_id: string
    chamfer_distance: number
    inference_time_ms: number
    pareto_dominated: boolean
  }>
}
