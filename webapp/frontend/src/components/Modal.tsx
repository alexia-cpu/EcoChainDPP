import { useEffect, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { XIcon } from './icons'

export function Modal({ title, onClose, children }: { title: string; onClose(): void; children: ReactNode }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  // Portal to <body>: the sticky top bar's backdrop-blur would otherwise trap the fixed overlay.
  return createPortal(
    <div className="fixed inset-0 z-[2000] flex items-center justify-center bg-slate-900/40 px-4" onMouseDown={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title}
        className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl" onMouseDown={(e) => e.stopPropagation()}>
        <div className="mb-5 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
          <button onClick={onClose} className="rounded-lg p-1 text-slate-500 hover:bg-slate-100" aria-label="Close">
            <XIcon className="h-5 w-5" />
          </button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  )
}

export function SuccessMessage({ text, onClose }: { text: string; onClose(): void }) {
  return (
    <div className="space-y-4">
      <p className="rounded-lg bg-brand-50 px-3 py-3 text-sm text-brand-800">✓ {text}</p>
      <button onClick={onClose} className="w-full rounded-lg border border-slate-300 px-4 py-2.5 font-medium hover:bg-slate-50">
        Close
      </button>
    </div>
  )
}
