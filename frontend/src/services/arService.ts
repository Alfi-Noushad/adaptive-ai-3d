import { api, unwrap } from './api'
import type { ApiEnvelope } from '../types/api'
import { AR_ASSET_PROJECT_PATH } from '../config/arAsset'

export interface ARAssetData {
  ar_asset_url?: string
  usdz_asset_url?: string
  ios_src?: string
  file_size_bytes?: number
  size_bytes?: number
  [key: string]: unknown
}

export async function getARAsset(projectId: string): Promise<ARAssetData> {
  const path = AR_ASSET_PROJECT_PATH.replace(
    '{projectId}',
    encodeURIComponent(projectId),
  )
  const response = await api.get<ApiEnvelope<ARAssetData>>(path)
  return unwrap(response.data)
}
