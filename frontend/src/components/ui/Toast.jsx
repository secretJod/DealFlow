import { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";
import Icon from "./Icon";
import { cn } from "../../lib/cn";

const ToastContext = createContext(null);

const STYLES = {
  success: { icon: "check", className: "text-success" },
  error: { icon: "alert", className: "text-danger" },
  info: { icon: "info", className: "text-brand-600 dark:text-brand-400" },
};

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const nextId = useRef(0);

  const dismiss = useCallback((id) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const show = useCallback(
    (message, { type = "info", duration = 4000 } = {}) => {
      const id = ++nextId.current;
      setToasts((t) => [...t.slice(-2), { id, message, type }]);
      if (duration) setTimeout(() => dismiss(id), duration);
      return id;
    },
    [dismiss],
  );
  const api = useMemo(
    () => ({
      show,
      success: (m, o) => show(m, { ...o, type: "success" }),
      error: (m, o) => show(m, { ...o, type: "error", duration: 6000 }),
      info: (m, o) => show(m, { ...o, type: "info" }),
      dismiss,
    }),
    [show, dismiss],
  );

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div aria-live="polite" aria-atomic="false" className="pointer-events-none fixed inset-x-0 bottom-4 z-[60] flex flex-col items-center gap-2 px-4 sm:items-end sm:right-4 sm:left-auto">
        {toasts.map((t) => (
          <div
            key={t.id}
            role={t.type === "error" ? "alert" : "status"}
            className="pointer-events-auto flex w-full max-w-sm items-start gap-3 rounded-xl border border-border bg-surface px-4 py-3 text-sm text-fg shadow-overlay animate-slide-up"
          >
            <Icon name={STYLES[t.type].icon} className={cn("mt-0.5 shrink-0", STYLES[t.type].className)} />
            <p className="flex-1">{t.message}</p>
            <button type="button" onClick={() => dismiss(t.id)} aria-label="Dismiss notification" className="rounded p-0.5 text-muted hover:text-fg">
              <Icon name="x" size={16} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used inside <ToastProvider>");
  return ctx;
}
