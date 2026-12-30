import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ARPage from './ARPage'
import { ApiRequestError } from '../services/api'

vi.mock('../services/arService', () => ({
  getARAsset: vi.fn(),
}))

import { getARAsset } from '../services/arService'

function renderPage(projectId = '42', search = '') {
  window.history.replaceState({}, '', `/ar/${projectId}${search}`)
  return render(
    <MemoryRouter initialEntries={[`/ar/${projectId}${search}`]}>
      <Routes>
        <Route path="/ar/:projectId" element={<ARPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('ARPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.history.replaceState({}, '', '/')
  })

  it('shows a loading skeleton first', () => {
    vi.mocked(getARAsset).mockImplementation(
      () => new Promise(() => undefined),
    )

    renderPage()

    expect(screen.getByText('Loading AR asset…')).toBeInTheDocument()
  })

  it('shows an envelope error state', async () => {
    vi.mocked(getARAsset).mockRejectedValue(
      new Error('AR asset was rejected by the backend'),
    )

    renderPage()

    expect(
      await screen.findByText('Unable to open AR'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('AR asset was rejected by the backend'),
    ).toBeInTheDocument()
  })

  it('shows expired or invalid link state for 404', async () => {
    vi.mocked(getARAsset).mockRejectedValue(
      new ApiRequestError('Project was not found', 404),
    )

    renderPage()

    expect(
      await screen.findByText('Expired or invalid link'),
    ).toBeInTheDocument()
  })

  it('renders the model-viewer success state and asset size', async () => {
    window.innerWidth = 375
    vi.mocked(getARAsset).mockResolvedValue({
      ar_asset_url: '/mesh-assets/projects/42/mesh_ar.glb',
      file_size_bytes: 3355443,
    })

    const { container } = renderPage()

    await waitFor(() => {
      expect(container.querySelector('model-viewer')).not.toBeNull()
    })
    expect(
      container.querySelector('model-viewer')?.getAttribute('src'),
    ).toBe('http://localhost:8000/mesh-assets/projects/42/mesh_ar.glb')
    expect(
      container.querySelector('model-viewer')?.getAttribute('ar-modes'),
    ).toBe('webxr')
    expect(screen.getByText('Asset size: 3.2 MB')).toBeInTheDocument()
    expect(
      screen.queryByText(/iPhone|USDZ/i),
    ).not.toBeInTheDocument()
  })

  it('shows Android AR setup links when the viewer reports AR unavailable', async () => {
    Object.defineProperty(window.navigator, 'userAgent', {
      configurable: true,
      value: 'Mozilla/5.0 (Linux; Android 13; SM-A226B) Chrome/120.0.0.0 Mobile',
    })
    vi.mocked(getARAsset).mockResolvedValue({
      ar_asset_url: '/mesh-assets/projects/42/mesh_ar.glb',
    })

    const { container } = renderPage()
    const viewer = await waitFor(() => {
      const element = container.querySelector('model-viewer')
      expect(element).not.toBeNull()
      return element as HTMLElement & {
        activateAR?: () => Promise<void>
        canActivateAR?: boolean
      }
    })
    Object.defineProperty(viewer, 'canActivateAR', { value: false })
    const activateAR = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(viewer, 'activateAR', { value: activateAR })
    fireEvent.load(viewer)

    const viewInARLink = await screen.findByRole('link', { name: 'View in AR with Scene Viewer' })
    expect(viewInARLink.getAttribute('href')).toContain('intent://arvr.google.com/scene-viewer/1.0?')
    expect(viewInARLink.getAttribute('href')).toContain('package=com.google.android.googlequicksearchbox')
    fireEvent.click(screen.getByRole('button', { name: 'View in AR' }))
    expect(viewer.getAttribute('ar-modes')).toBe('webxr')
    expect(activateAR).not.toHaveBeenCalled()
    expect(await screen.findByRole('alert')).toHaveTextContent('does not report WebXR AR support')
    expect(await screen.findByRole('link', { name: 'Google Play Services for AR' }))
      .toHaveAttribute('href', 'https://play.google.com/store/apps/details?id=com.google.ar.core')
    expect(screen.getByRole('link', { name: 'Google app' }))
      .toHaveAttribute('href', 'https://play.google.com/store/apps/details?id=com.google.android.googlequicksearchbox')
  })

  it('starts browser WebXR only when the model viewer reports support', async () => {
    Object.defineProperty(window.navigator, 'userAgent', {
      configurable: true,
      value: 'Mozilla/5.0 (Linux; Android 13; SM-A226B) Chrome/120.0.0.0 Mobile',
    })
    vi.mocked(getARAsset).mockResolvedValue({
      ar_asset_url: '/mesh-assets/projects/42/mesh_ar.glb',
    })

    const { container } = renderPage()
    const viewer = await waitFor(() => {
      const element = container.querySelector('model-viewer')
      expect(element).not.toBeNull()
      return element as HTMLElement & {
        activateAR?: () => Promise<void>
        canActivateAR?: boolean
      }
    })
    const activateAR = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(viewer, 'canActivateAR', { value: true })
    Object.defineProperty(viewer, 'activateAR', { value: activateAR })
    fireEvent.load(viewer)
    fireEvent.click(await screen.findByRole('button', { name: 'View in AR' }))

    expect(viewer.getAttribute('ar-modes')).toBe('webxr')
    expect(activateAR).toHaveBeenCalledOnce()
  })
})
