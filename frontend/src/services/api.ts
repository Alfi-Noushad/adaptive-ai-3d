import axios, { AxiosError } from 'axios'
import type { ApiEnvelope } from '../types/api'

const configuredApiBaseURL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

export class ApiRequestError extends Error {
  statusCode?: number

  constructor(message: string, statusCode?: number) {
    super(message)
    this.name = 'ApiRequestError'
    this.statusCode = statusCode
  }
}

export const api = axios.create({
  baseURL: new URL(configuredApiBaseURL, window.location.origin).toString(),
  timeout: 30_000,
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiEnvelope<unknown>>) => {
    if (!error.response) {
      const baseURL = error.config?.baseURL || api.defaults.baseURL || 'the configured API URL'
      return Promise.reject(new ApiRequestError(error.code === 'ECONNABORTED'
        ? `The API at ${baseURL} timed out. Please try again.`
        : `Cannot reach the API at ${baseURL}. Make sure the app is running and, on a phone, open the current HTTPS link printed by run_app.sh.`, undefined))
    }
    const payload = error.response.data
    const detail = (payload as unknown as { detail?: string })?.detail
    const message = payload?.message || (typeof payload?.error === 'string' ? payload.error : undefined) || detail
    return Promise.reject(new ApiRequestError(
      message || `Request failed (${error.response.status}). Please try again.`,
      error.response.status,
    ))
  },
)

export function unwrap<T>(payload: ApiEnvelope<T>): T {
  if (payload.status !== 'success') throw new Error(payload.message || 'The request failed.')
  return payload.data
}
