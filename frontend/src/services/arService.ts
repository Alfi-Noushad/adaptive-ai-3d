import { api, unwrap } from './api'
import type { ApiEnvelope } from '../types/api'
import { AR_PREPARATION_PROJECT_PATH } from '../config/arAsset'

export interface ARAssetData {
  ar_asset_url?: string
  file_size_bytes?: number
  size_bytes?: number
  [key: string]: unknown
}

interface PreparedARAsset {
  download_url?: string
  report?: {
    size_bytes?: number
  }
}

export async function getARAsset(projectId: string): Promise<ARAssetData> {
  const path = AR_PREPARATION_PROJECT_PATH.replace(
    '{projectId}',
    encodeURIComponent(projectId),
  )
  const response = await api.post<ApiEnvelope<PreparedARAsset>>(path)
  const prepared = unwrap(response.data)
  const assetUrl = prepared.download_url
  if (typeof assetUrl !== 'string' || !assetUrl.trim()) {
    throw new Error('The backend did not return the prepared AR model URL.')
  }

  return {
    ar_asset_url: assetUrl,
    size_bytes: prepared.report?.size_bytes,
  }
}
