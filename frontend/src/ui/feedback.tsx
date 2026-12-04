/**
 * Feedback & overlay components. Every async surface in DISHA must be able to
 * render loading → success | empty | error. These are the four states.
 */
import { ReactNode, useEffect, useRef } from "react";
import { AlertTriangle, Check, Inbox, Loader2, X } from "lucide-react";
import { Button, Card } from "./primitives";

/* -------------------------------------------------------------------------- */
/* States                                                                     */
/* -------------------------------------------------------------------------- */

export function EmptyState({
  title,
  hint,
  action,
  icon,
  mascot,
  className = "",
}: {
  title: string;
  hint?: string;
  action?: ReactNode;
  icon?: ReactNode;
  mascot?: ReactNode;
  className?: string;
}) {
  return (
    <div className={`flex flex-col items-center justify-center px-6 py-10 text-center ${className}`}>
      {mascot ? (
        <div className="mb-3">{mascot}</div>
      ) : (
        <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-nv-50 text-ink-4">
          {icon ?? <Inbox size={22} aria-hidden />}
        </div>
      )}
      <p className="text-h3 font-semibold text-ink">{title}</p>
      {hint && <p className="mt-1 max-w-sm text-body-sm text-ink-3">{hint}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function LoadingState({
  label = "Loading…",
  rows = 3,
  className = "",
}: {
  label?: string;
  rows?: number;
  className?: string;
}) {
  return (
    <div className={`space-y-3 p-4 ${className}`} aria-busy="true" aria-live="polite">
      <div className="flex items-center gap-2 text-body-sm text-ink-3">
        <Loader2 size={15} className="animate-spin text-bl-500" aria-hidden />
        {label}
      </div>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="space-y-2 rounded-md border border-line p-3">
          <div className="h-3 w-1/3 animate-pulse rounded bg-nv-100" />
          <div className="h-3 w-2/3 animate-pulse rounded bg-nv-100" />
        </div>
      ))}
    </div>
  );
}

export function ErrorState({
  title = "Something went wrong",
  detail,
  onRetry,
  retryLabel = "Try again",
  className = "",
}: {
  title?: string;
  detail?: string | null;
  onRetry?: () => void;
  retryLabel?: string;
  className?: string;
}) {
  return (
    <Card className="border-state-danger/30 bg-state-danger-soft/40 p-4">
      <div className={`flex items-start gap-3 ${className}`}>
        <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-state-danger-soft text-state-danger">
          <AlertTriangle size={16} aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-h3 font-semibold text-ink" role="alert">
            {title}
          </p>
          {detail && <p className="mt-1 break-words text-body-sm text-ink-2">{detail}</p>}
        </div>
        {onRetry && (
          <Button variant="secondary" size="sm" onClick={onRetry}>
            {retryLabel}
          </Button>
        )}
      </div>
    </Card>
  );
}

export function SuccessState({
  title,
  detail,
  next,
  className = "",
}: {
  title: string;
  detail?: ReactNode;
  next?: ReactNode;
  className?: string;
}) {
  return (
    <Card className="border-state-success/30 bg-state-success-soft/40 p-4">
      <div className={`flex items-start gap-3 ${className}`} role="status">
        <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-state-success text-white">
          <Check size={16} aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-h3 font-semibold text-ink">{title}</p>
          {detail && <div className="mt-1 text-body-sm text-ink-2">{detail}</div>}
          {next && <div className="mt-3">{next}</div>}
        </div>
      </div>
    </Card>
  );
}

/* -------------------------------------------------------------------------- */
/* Overlays                                                                   */
/* -------------------------------------------------------------------------- */

function useEscape(active: boolean, onClose: () => void) {
  const ref = useRef(onClose);
  ref.current = onClose;
  useEffect(() => {
    if (!active) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") ref.current();
    };
    document.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [active]);
}

export function Modal({
  open,
  onClose,
  title,
  children,
  footer,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  useEscape(open, onClose);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center sm:items-center">
      <div
        className="absolute inset-0 animate-fade-in bg-nv-950/50 backdrop-blur-[2px]"
        onClick={onClose}
        aria-hidden
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="relative z-10 w-full max-w-lg animate-scale-in rounded-t-xl bg-surface p-5 shadow-e3 sm:rounded-xl"
      >
        <div className="mb-3 flex items-start justify-between gap-3">
          <h2 className="text-h2 font-bold text-ink">{title}</h2>
          <button
            onClick={onClose}
            aria-label="Close dialog"
            className="-mr-1 -mt-1 flex h-9 w-9 items-center justify-center rounded-md text-ink-3 hover:bg-nv-50"
          >
            <X size={18} aria-hidden />
          </button>
        </div>
        <div className="text-body-sm text-ink-2">{children}</div>
        {footer && <div className="mt-5 flex justify-end gap-2">{footer}</div>}
      </div>
    </div>
  );
}

/** Mobile bottom sheet; becomes a centred modal on larger screens. */
export function Sheet({
  open,
  onClose,
  title,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
}) {
  useEscape(open, onClose);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center sm:justify-center">
      <div className="absolute inset-0 animate-fade-in bg-nv-950/50" onClick={onClose} aria-hidden />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="relative z-10 max-h-[85vh] w-full animate-slide-up overflow-y-auto rounded-t-xl bg-surface p-5 shadow-e3 sm:max-w-lg sm:animate-scale-in sm:rounded-xl"
      >
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-h2 font-bold text-ink">{title}</h2>
          <button
            onClick={onClose}
            aria-label="Close"
            className="flex h-9 w-9 items-center justify-center rounded-md text-ink-3 hover:bg-nv-50"
          >
            <X size={18} aria-hidden />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function ConfirmationDialog({
  open,
  title,
  body,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  destructive = false,
  busy = false,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  body: ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  destructive?: boolean;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <Modal
      open={open}
      onClose={onCancel}
      title={title}
      footer={
        <>
          <Button variant="secondary" onClick={onCancel} disabled={busy}>
            {cancelLabel}
          </Button>
          <Button
            variant={destructive ? "danger" : "primary"}
            onClick={onConfirm}
            loading={busy}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      {body}
    </Modal>
  );
}

/* -------------------------------------------------------------------------- */
/* Toast                                                                      */
/* -------------------------------------------------------------------------- */

export type ToastTone = "success" | "error" | "info";
export interface ToastMessage {
  id: number;
  tone: ToastTone;
  message: string;
}

export function ToastStack({
  toasts,
  onDismiss,
}: {
  toasts: ToastMessage[];
  onDismiss: (id: number) => void;
}) {
  if (toasts.length === 0) return null;
  return (
    <div
      className="pointer-events-none fixed inset-x-0 bottom-20 z-[60] flex flex-col items-center gap-2 px-4 sm:bottom-6"
      role="status"
      aria-live="polite"
    >
      {toasts.map((t) => (
        <div
          key={t.id}
          className={`pointer-events-auto flex w-full max-w-md animate-fade-up items-start gap-2.5 rounded-md border px-3.5 py-2.5 shadow-e2 ${
            t.tone === "error"
              ? "border-state-danger/30 bg-surface text-ink"
              : t.tone === "success"
                ? "border-state-success/30 bg-surface text-ink"
                : "border-bl-200 bg-surface text-ink"
          }`}
        >
          <span
            className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-white ${
              t.tone === "error"
                ? "bg-state-danger"
                : t.tone === "success"
                  ? "bg-state-success"
                  : "bg-bl-500"
            }`}
          >
            {t.tone === "error" ? <AlertTriangle size={12} /> : <Check size={12} />}
          </span>
          <p className="flex-1 text-body-sm">{t.message}</p>
          <button
            onClick={() => onDismiss(t.id)}
            aria-label="Dismiss message"
            className="text-ink-4 hover:text-ink"
          >
            <X size={14} />
          </button>
        </div>
      ))}
    </div>
  );
}
