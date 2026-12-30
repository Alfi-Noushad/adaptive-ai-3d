import { AxiosHeaders, type AxiosResponse } from 'axios'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from './api'
import { getARAsset } from './arService'
import type { ApiEnvelope } from '../types/api'

describe('getARAsset', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('prepares the AR mesh and maps the generated download URL', async () => {
    const response: AxiosResponse<ApiEnvelope<{
      download_url: string
      report: { size_bytes: number }
    }>> = {
      data: {
        status: 'success',
        message: 'AR-ready GLB generated',
        data: {
          download_url: '/mesh-assets/projects/42/mesh_ar.glb',
          report: { size_bytes: 4096 },
        },
        error: null,
        timestamp: '',
      },
      status: 200,
      statusText: 'OK',
      headers: new AxiosHeaders(),
      config: { headers: new AxiosHeaders() },
    }
    const post = vi.spyOn(api, 'post').mockResolvedValue(response)

    await expect(getARAsset('42')).resolves.toEqual({
      ar_asset_url: '/mesh-assets/projects/42/mesh_ar.glb',
      size_bytes: 4096,
    })
    expect(post).toHaveBeenCalledWith('/projects/42/ar')
  })

  it('rejects a successful response without a model URL', async () => {
    const response: AxiosResponse<ApiEnvelope<{ download_url?: string }>> = {
      data: {
        status: 'success',
        message: 'AR-ready GLB generated',
        data: {},
        error: null,
        timestamp: '',
      },
      status: 200,
      statusText: 'OK',
      headers: new AxiosHeaders(),
      config: { headers: new AxiosHeaders() },
    }
    vi.spyOn(api, 'post').mockResolvedValue(response)

    await expect(getARAsset('42')).rejects.toThrow(
      'The backend did not return the prepared AR model URL.',
    )
  })
})
