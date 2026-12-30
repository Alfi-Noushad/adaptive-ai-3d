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

type ARModelViewer = HTMLElement & {
  canActivateAR?: boolean
  activateAR?: () => void | Promise<void>
}

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return ''
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function resolveAssetUrl(url: string): string {
  return new URL(url, api.defaults.baseURL).toString()
}

function sceneViewerIntent(
  modelUrl: string,
  fallbackUrl: string,
  title: string,
  pkg = 'com.google.android.googlequicksearchbox',
  mode = 'ar_preferred',
): string {
  const query = [
    `file=${encodeURIComponent(modelUrl)}`,
    `mode=${encodeURIComponent(mode)}`,
    `title=${encodeURIComponent(title)}`,
  ].join('&')
  return `intent://arvr.google.com/scene-viewer/1.0?${query}#Intent;scheme=https;package=${pkg};action=android.intent.action.VIEW;S.browser_fallback_url=${encodeURIComponent(fallbackUrl)};end;`
}

export default function ARPage() {
  const { projectId = '' } = useParams()
  const isAndroid = /Android/i.test(navigator.userAgent)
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
  const [arLaunchError, setArLaunchError] = useState<string | null>(null)
  const viewerRef = useRef<ARModelViewer | null>(null)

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

    const viewer = viewerRef.current
    if (!viewer) return

    function updateSupport() {
      const supported = typeof viewer?.canActivateAR === 'boolean'
        ? viewer.canActivateAR
        : false
      setArSupported(supported)
    }

    viewer.addEventListener('load', updateSupport)
    viewer.addEventListener('ar-status', updateSupport)
    updateSupport()
    return () => {
      viewer.removeEventListener('load', updateSupport)
      viewer.removeEventListener('ar-status', updateSupport)
    }
  }, [pageState])

  function activateBrowserAR() {
    setArLaunchError(null)
    const viewer = viewerRef.current
    if (!viewer?.activateAR) {
      setArLaunchError('This browser does not support WebXR AR. Try opening the page in Chrome.')
      return
    }
    if (viewer.canActivateAR !== true) {
      setArLaunchError('This phone or browser does not report WebXR AR support. Try Chrome with Google Play Services for AR updated.')
      return
    }

    try {
      const result = viewer.activateAR()
      void Promise.resolve(result).catch((cause: unknown) => {
        setArLaunchError(cause instanceof Error
          ? `Browser AR could not start: ${cause.message}`
          : 'Browser AR could not start. Check that this phone and browser support ARCore.')
      })
    } catch (cause: unknown) {
      setArLaunchError(cause instanceof Error
        ? `Browser AR could not start: ${cause.message}`
        : 'Browser AR could not start. Check that this phone and browser support ARCore.')
    }
  }

  let content: React.ReactNode

  if (pageState.type === 'loading') {
    content = (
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
  } else if (pageState.type === 'error') {
    content = (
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
  } else {
    const asset = pageState.asset
    const glbUrl = resolveAssetUrl(asset.ar_asset_url as string)
    const sizeBytes = asset.file_size_bytes ?? asset.size_bytes
    const sizeLabel = typeof sizeBytes === 'number' ? formatBytes(sizeBytes) : ''

    content = (
      <main className="min-h-screen bg-slate-950 px-3 py-4 text-white sm:px-6">
        <section className="mx-auto w-full max-w-3xl">
          <div className="mb-3 flex items-center gap-2">
            <FiBox aria-hidden="true" />
            <h1 className="text-lg font-semibold">View on phone</h1>
          </div>

          {React.createElement('model-viewer', {
            ref: viewerRef,
            src: glbUrl,
            ar: true,
            'ar-modes': 'webxr',
            'camera-controls': true,
            'shadow-intensity': '1',
            'touch-action': 'pan-y',
            alt: `3D model for project ${projectId}`,
            className: 'ar-model-viewer h-[70vh] min-h-[420px] w-full rounded-2xl bg-slate-900',
          })}

          {isAndroid && (
            <Button
              type="button"
              className="mt-3 w-full"
              onClick={activateBrowserAR}
            >
              View in AR
            </Button>
          )}

          {isAndroid && (
            <a
              href={sceneViewerIntent(glbUrl, window.location.href, `Project ${projectId}`)}
              className="mt-3 inline-flex h-11 w-full items-center justify-center rounded-md border border-white/20 px-6 text-sm font-medium text-white transition-opacity hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              View in AR with Scene Viewer
            </a>
          )}

          {arLaunchError && (
            <p role="alert" className="mt-3 rounded-lg bg-slate-900 p-3 text-sm text-slate-300">
              {arLaunchError}
            </p>
          )}

          {arSupported === false && (
            <p role="status" className="mt-3 rounded-lg bg-slate-900 p-3 text-sm text-slate-300">
              This browser did not expose its built-in AR launch button.
              {isAndroid ? (
                <>
                  {' '}Try Scene Viewer above, or use browser AR if WebXR is supported. Make sure Chrome is up to date and both{' '}
                  <a
                    href="https://play.google.com/store/apps/details?id=com.google.ar.core"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="underline"
                  >
                    Google Play Services for AR
                  </a>{' '}
                  and the{' '}
                  <a
                    href="https://play.google.com/store/apps/details?id=com.google.android.googlequicksearchbox"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="underline"
                  >
                    Google app
                  </a>{' '}
                  are installed and up to date. Reload this page after any update.
                </>
              ) : (
                ' Browser AR requires a supported device and browser.'
              )}
              {' '}The 3D model still works here.
            </p>
          )}
          {sizeLabel && (
            <p className="mt-2 text-xs text-slate-500">Asset size: {sizeLabel}</p>
          )}
        </section>
      </main>
    )
  }

  return content
}
