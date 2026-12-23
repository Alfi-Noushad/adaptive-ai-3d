import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ARLinkModal from './ARLinkModal'

describe('ARLinkModal', () => {
  beforeEach(() => {
    vi.stubEnv('VITE_PUBLIC_BASE_URL', 'https://ar.example.test')
  })

  afterEach(() => {
    vi.unstubAllEnvs()
  })

  it('renders the QR for the project AR page URL', () => {
    render(
      <ARLinkModal open projectId="42" onClose={vi.fn()} />,
    )

    expect(
      screen.getByRole('img', {
        name: 'QR code for https://ar.example.test/ar/42',
      }),
    ).toBeInTheDocument()
    expect(
      screen.getByDisplayValue('https://ar.example.test/ar/42'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Scan with your phone camera, then open the dedicated AR page.'),
    ).toBeInTheDocument()
  })

  it('shows the localhost warning', () => {
    vi.stubEnv('VITE_PUBLIC_BASE_URL', 'http://localhost:5173')

    render(
      <ARLinkModal open projectId="42" onClose={vi.fn()} />,
    )

    expect(
      screen.getByRole('alert'),
    ).toHaveTextContent(
      'Phone cannot reach localhost',
    )
  })

  it('copies the AR link and closes with Escape', () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: { writeText },
    })
    const onClose = vi.fn()

    render(
      <ARLinkModal open projectId="42" onClose={onClose} />,
    )

    fireEvent.click(screen.getByRole('button', { name: 'Copy AR page link' }))
    expect(writeText).toHaveBeenCalledWith('https://ar.example.test/ar/42')

    fireEvent.keyDown(document, { key: 'Escape' })
    expect(onClose).toHaveBeenCalledOnce()
  })
})
