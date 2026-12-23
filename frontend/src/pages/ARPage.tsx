import React, { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { FiBox, FiRefreshCw } from 'react-icons/fi'
import { ApiRequestError, api } from '../services/api'
import { getARAsset, type ARAssetData } from '../services/arService'
import { Button } from '../components/ui/Button'

type ARPageState =
  | { type: 'loading' }
  | { type: 'error'; message: string; invalidLink?: boolean }
  | { type: 'success'; asset: ARAssetData }

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return ''
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function resolveAssetUrl(url: string): string {
  return new URL(url, api.defaults.baseURL).toString()
}

export default function ARPage() {
  const { projectId = '' } = useParams()
  const [pageState, setPageState] = useState<ARPageState>(
    projectId.trim()
      ? { type: 'loading' }
      : {
          type: 'error',
          message: 'This AR link is invalid or incomplete.',
          invalidLink: true,
        },
  )
  const [refresh, setRefresh] = useState(0)
  const [arSupported, setArSupported] = useState<boolean | null>(null)
  const viewerRef = useRef<HTMLElement | null>(null)

  useEffect(() => {
    let active = true

    if (!projectId.trim()) return

    getARAsset(projectId)
      .then((asset) => {
        if (!active) return
        if (!asset.ar_asset_url) {
          setPageState({
            type: 'error',
            message: 'This project does not have an AR asset yet.',
          })
          return
        }
        setPageState({ type: 'success', asset })
      })
      .catch((cause: unknown) => {
        if (!active) return
        if (cause instanceof ApiRequestError
          && (cause.statusCode === 404 || cause.statusCode === 410)) {
          setPageState({
            type: 'error',
            message: cause.message || 'This AR link is expired or invalid.',
            invalidLink: true,
          })
          return
        }
        setPageState({
          type: 'error',
          message: cause instanceof Error
            ? cause.message
            : 'Could not load this AR asset.',
        })
      })

    return () => {
      active = false
    }
  }, [projectId, refresh])

  useEffect(() => {
    if (pageState.type !== 'success') return

    const viewer = viewerRef.current as (HTMLElement & {
      canActivateAR?: boolean
    }) | null
    if (!viewer) return

    function updateSupport() {
      const supported = typeof viewer?.canActivateAR === 'boolean'
        ? viewer.canActivateAR
        : false
      setArSupported(supported)
    }

    viewer.addEventListener('load', updateSupport)
    return () => viewer.removeEventListener('load', updateSupport)
  }, [pageState])

  if (pageState.type === 'loading') {
    return (
      <main className="grid min-h-screen place-items-center bg-slate-950 px-4">
        <section
          aria-live="polite"
          className="w-full max-w-md rounded-2xl border border-white/10 bg-slate-900 p-5 text-white"
        >
          <div className="h-6 w-32 animate-pulse rounded bg-slate-700" />
          <div className="mt-5 aspect-square animate-pulse rounded-xl bg-slate-800" />
          <p className="mt-4 text-center text-sm text-slate-300">
            Loading AR asset…
          </p>
        </section>
      </main>
    )
  }

  if (pageState.type === 'error') {
    return (
      <main className="grid min-h-screen place-items-center bg-slate-950 px-4 text-white">
        <section
          role="alert"
          className="w-full max-w-md rounded-2xl border border-red-400/20 bg-slate-900 p-5"
        >
          <h1 className="text-xl font-semibold">
            {pageState.invalidLink ? 'Expired or invalid link' : 'Unable to open AR'}
          </h1>
          <p className="mt-3 text-sm text-slate-300">{pageState.message}</p>
          {!pageState.invalidLink && (
            <Button
              type="button"
              variant="outline"
              className="mt-5 border-white/20 text-white"
              onClick={() => {
                setPageState({ type: 'loading' })
                setRefresh((value) => value + 1)
              }}
            >
              <FiRefreshCw aria-hidden="true" />
              Try again
            </Button>
          )}
        </section>
      </main>
    )
  }

  const asset = pageState.asset
  const glbUrl = resolveAssetUrl(asset.ar_asset_url as string)
  const iosUrl = asset.ios_src || asset.usdz_asset_url
  const sizeBytes = asset.file_size_bytes ?? asset.size_bytes
  const sizeLabel = typeof sizeBytes === 'number' ? formatBytes(sizeBytes) : ''

  return (
    <main className="min-h-screen bg-slate-950 px-3 py-4 text-white sm:px-6">
      <section className="mx-auto w-full max-w-3xl">
        <div className="mb-3 flex items-center gap-2">
          <FiBox aria-hidden="true" />
          <h1 className="text-lg font-semibold">View on phone</h1>
        </div>

        {React.createElement('model-viewer', {
          ref: viewerRef,
          src: glbUrl,
          ...(iosUrl ? { 'ios-src': resolveAssetUrl(iosUrl) } : {}),
          ar: '',
          'ar-modes': 'webxr scene-viewer quick-look',
          'camera-controls': '',
          'shadow-intensity': '1',
          'touch-action': 'pan-y',
          alt: `3D model for project ${projectId}`,
          className: 'h-[70vh] min-h-[420px] w-full rounded-2xl bg-slate-900',
        })}

        {arSupported === false && (
          <p role="status" className="mt-3 rounded-lg bg-slate-900 p-3 text-sm text-slate-300">
            AR is not supported on this device. You can still use the regular 3D view and camera controls.
          </p>
        )}
        {!iosUrl && (
          <p className="mt-3 text-sm text-slate-400">
            USDZ is not available for this asset. iPhone users may use the GLB in Scene Viewer-compatible browsers.
          </p>
        )}
        {sizeLabel && (
          <p className="mt-2 text-xs text-slate-500">Asset size: {sizeLabel}</p>
        )}
      </section>
    </main>
  )
}
