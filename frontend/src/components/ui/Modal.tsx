import { useEffect, useId, useRef } from 'react'
import type { ReactNode } from 'react'
import { X } from 'lucide-react'

interface ModalProps {
  open: boolean
  onClose: () => void
  title: string
  description?: string
  /** Konten body modal (scrollable) */
  children: ReactNode
  /** Aksi di bagian bawah modal */
  footer?: ReactNode
  maxWidthClass?: string
  dismissible?: boolean
}

export const Modal = ({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  maxWidthClass = 'sm:max-w-3xl',
  dismissible = true,
}: ModalProps) => {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  const descriptionId = useId()

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (open && !dialog.open) dialog.showModal()
    if (!open && dialog.open) dialog.close()
    return () => { if (dialog.open) dialog.close() }
  }, [open])

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      aria-describedby={description ? descriptionId : undefined}
      closedby={dismissible ? 'closerequest' : 'none'}
      onCancel={(event) => {
        if (!dismissible) event.preventDefault()
        else onClose()
      }}
      onClose={() => { if (open && !dialogRef.current?.open) onClose() }}
      className={`m-auto max-h-dvh w-full max-w-none overflow-hidden overscroll-contain backdrop:overflow-hidden backdrop:overscroll-contain border-0 bg-transparent p-0 text-slate-900 backdrop:bg-black/40 sm:max-h-[calc(100dvh-3rem)] ${maxWidthClass}`}
    >
      <div
        className="flex max-h-dvh w-full flex-col overflow-hidden bg-white shadow-2xl sm:max-h-[calc(100dvh-3rem)] sm:rounded-2xl"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4 px-5 py-4 border-b border-gray-100 shrink-0">
          <div className="min-w-0">
            <h2 id={titleId} className="text-base font-bold text-gray-900">{title}</h2>
            {description && <p id={descriptionId} className="mt-1 text-sm leading-5 text-gray-500">{description}</p>}
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={!dismissible}
            aria-label="Tutup"
            className="w-11 h-11 -mr-2 -mt-1 shrink-0 grid place-items-center text-gray-500 hover:bg-gray-100 rounded-xl transition disabled:cursor-not-allowed disabled:opacity-40"
          >
            <X className="w-4.5 h-4.5" />
          </button>
        </div>

        {/* Body (scrollable) */}
        <div className="overflow-y-auto overflow-x-hidden overscroll-contain custom-scrollbar p-5 flex-1 min-h-0">{children}</div>

        {/* Footer */}
        {footer && (
          <div className="px-5 py-4 border-t border-gray-100 shrink-0 bg-gray-50/60">{footer}</div>
        )}
      </div>
    </dialog>
  )
}
