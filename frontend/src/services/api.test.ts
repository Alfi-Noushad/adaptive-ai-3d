import { describe, expect, it, vi } from 'vitest'

describe('API base URL', () => {
  it('resolves a relative API base against the current site origin', async () => {
    vi.stubEnv('VITE_API_BASE_URL', '/api')
    vi.resetModules()
    try {
      const { api } = await import('./api')
      expect(api.defaults.baseURL).toBe(new URL('/api', window.location.origin).toString())
    } finally {
      vi.unstubAllEnvs()
      vi.resetModules()
    }
  })
})
