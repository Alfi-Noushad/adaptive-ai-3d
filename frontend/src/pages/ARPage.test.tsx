import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ARPage from './ARPage'
import { ApiRequestError } from '../services/api'

vi.mock('../services/arService', () => ({
  getARAsset: vi.fn(),
}))

import { getARAsset } from '../services/arService'

function renderPage(projectId = '42') {
  return render(
    <MemoryRouter initialEntries={[`/ar/${projectId}`]}>
      <Routes>
        <Route path="/ar/:projectId" element={<ARPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('ARPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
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
    expect(screen.getByText('Asset size: 3.2 MB')).toBeInTheDocument()
    expect(
      screen.getByText(/USDZ is not available/i),
    ).toBeInTheDocument()
  })
})
