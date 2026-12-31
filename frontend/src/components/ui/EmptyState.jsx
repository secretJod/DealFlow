import Icon from "./Icon";
import { cn } from "../../lib/cn";

function EmptyState({ icon = "search", title, description, action, tone = "neutral", className }) {
  return (
    <div className={cn("flex flex-col items-center text-center px-6 py-14 rounded-xl border border-dashed border-border bg-surface", className)}>
      <span
        className={cn(
          "mb-4 flex h-12 w-12 items-center justify-center rounded-full",
          tone === "danger" ? "bg-red-50 text-danger dark:bg-red-900/30" : "bg-brand-50 text-brand-600 dark:bg-brand-900/40 dark:text-brand-300",
        )}
      >
        <Icon name={icon} size={22} />
      </span>
      <h2 className="text-lg font-semibold text-fg">{title}</h2>
      {description && <p className="mt-1 max-w-sm text-sm text-muted">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export default EmptyState;
