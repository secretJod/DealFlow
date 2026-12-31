import { forwardRef, useId } from "react";
import { cn } from "../../lib/cn";

const fieldBase =
  "w-full rounded-lg border bg-surface text-fg placeholder:text-muted/70 transition-colors " +
  "focus:outline-none focus:ring-2 focus:ring-ring/40 focus:border-ring disabled:opacity-60";

/** Label + control + hint/error, wired with aria-describedby / aria-invalid. */
function Field({ id, label, hint, error, required, children, className }) {
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  return (
    <div className={cn("space-y-1.5", className)}>
      {label && (
        <label htmlFor={id} className="block text-sm font-medium text-fg">
          {label}
          {required && <span className="text-danger ml-0.5" aria-hidden="true">*</span>}
        </label>
      )}
      {children({ describedBy: [hintId, errorId].filter(Boolean).join(" ") || undefined })}
      {hint && !error && <p id={hintId} className="text-xs text-muted">{hint}</p>}
      {error && <p id={errorId} role="alert" className="text-xs font-medium text-danger">{error}</p>}
    </div>
  );
}

export const Input = forwardRef(function Input({ label, hint, error, className, inputClassName, leading, id, required, ...rest }, ref) {
  const autoId = useId();
  const fieldId = id || autoId;
  return (
    <Field id={fieldId} label={label} hint={hint} error={error} required={required} className={className}>
      {({ describedBy }) => (
        <div className="relative">
          {leading && <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-muted">{leading}</span>}
          <input
            ref={ref}
            id={fieldId}
            required={required}
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy}
            className={cn(fieldBase, "h-11 px-3", leading && "pl-10", error ? "border-danger" : "border-border", inputClassName)}
            {...rest}
          />
        </div>
      )}
    </Field>
  );
});

export const Textarea = forwardRef(function Textarea({ label, hint, error, className, id, required, rows = 4, ...rest }, ref) {
  const autoId = useId();
  const fieldId = id || autoId;
  return (
    <Field id={fieldId} label={label} hint={hint} error={error} required={required} className={className}>
      {({ describedBy }) => (
        <textarea
          ref={ref}
          id={fieldId}
          rows={rows}
          required={required}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          className={cn(fieldBase, "px-3 py-2.5 resize-y", error ? "border-danger" : "border-border")}
          {...rest}
        />
      )}
    </Field>
  );
});

export const Select = forwardRef(function Select({ label, hint, error, className, id, required, children, ...rest }, ref) {
  const autoId = useId();
  const fieldId = id || autoId;
  return (
    <Field id={fieldId} label={label} hint={hint} error={error} required={required} className={className}>
      {({ describedBy }) => (
        <select
          ref={ref}
          id={fieldId}
          required={required}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          className={cn(fieldBase, "h-11 px-3 pr-8", error ? "border-danger" : "border-border")}
          {...rest}
        >
          {children}
        </select>
      )}
    </Field>
  );
});

export default Input;
