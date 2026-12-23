import { useCallback, useEffect, useRef, useState } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import { FiCopy, FiX } from 'react-icons/fi'
import { Button } from '../ui/Button'
import { getArLink, isLocalhostUrl } from '../../config/publicUrl'

interface ARLinkModalProps {
  open: boolean
  projectId: string
  onClose: () => void
}

export default function ARLinkModal({
  open,
  projectId,
  onClose,
}: ARLinkModalProps) {
  const closeButtonRef = useRef<HTMLButtonElement>(null)
  const [copied, setCopied] = useState(false)

  const arLink = getArLink(projectId)
  const localhostWarning = isLocalhostUrl(arLink)

  const closeModal = useCallback(() => {
    setCopied(false)
    onClose()
  }, [onClose])

  useEffect(() => {
    if (!open) return
    closeButtonRef.current?.focus()

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') closeModal()
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [open, closeModal])

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(arLink)
      setCopied(true)
    } catch {
      setCopied(false)
    }
  }

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-50 grid place-items-center bg-slate-950/60 p-4"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) closeModal()
      }}
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="ar-qr-title"
        aria-describedby="ar-qr-instructions"
        className="w-full max-w-md rounded-2xl border border-border bg-card p-5 shadow-xl"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="ar-qr-title" className="text-lg font-semibold">
              View in AR
            </h2>
            <p id="ar-qr-instructions" className="mt-1 text-sm text-muted-foreground">
              Scan with your phone camera, then open the dedicated AR page.
            </p>
          </div>
          <button
            ref={closeButtonRef}
            type="button"
            onClick={closeModal}
            aria-label="Close View in AR dialog"
            className="grid h-10 w-10 shrink-0 place-items-center rounded-md border border-border hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <FiX aria-hidden="true" />
          </button>
        </div>

        {localhostWarning && (
          <p role="alert" className="mt-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
            Phone cannot reach localhost. Use your LAN IP or a tunnel for VITE_PUBLIC_BASE_URL.
          </p>
        )}

        <div className="mt-5 grid place-items-center rounded-xl border border-border bg-white p-5">
          <QRCodeSVG
            value={arLink}
            size={220}
            level="M"
            includeMargin
            role="img"
            aria-label={`QR code for ${arLink}`}
          />
        </div>

        <div className="mt-4 flex items-center gap-2">
          <input
            readOnly
            value={arLink}
            aria-label="AR page link"
            className="min-w-0 flex-1 rounded-md border border-border bg-background px-3 py-2 text-sm"
            onFocus={(event) => event.currentTarget.select()}
          />
          <Button
            type="button"
            variant="outline"
            onClick={copyLink}
            aria-label="Copy AR page link"
          >
            <FiCopy aria-hidden="true" />
            {copied ? 'Copied' : 'Copy'}
          </Button>
        </div>
      </section>
    </div>
  )
}
