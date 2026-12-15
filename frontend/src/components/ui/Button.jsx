import { forwardRef } from "react";
import { Link } from "react-router-dom";
import { cn } from "../../lib/cn";
import Spinner from "./Spinner";

const VARIANTS = {
  primary: "bg-brand-600 text-white hover:bg-brand-700 active:bg-brand-800 shadow-card",
  secondary: "bg-surface text-fg border border-border hover:bg-surface-2",
  ghost: "text-fg hover:bg-surface-2",
  danger: "bg-danger text-white hover:bg-red-700",
  link: "text-brand-600 dark:text-brand-400 hover:underline underline-offset-4 px-0 h-auto",
};

const SIZES = {
  sm: "h-9 px-3 text-sm gap-1.5",
  md: "h-11 px-4 text-sm gap-2",
  lg: "h-12 px-6 text-base gap-2",
  icon: "h-10 w-10 justify-center",
};

/**
 * Button. Pass `to` to render a router Link styled as a button,
 * `loading` to show a spinner and disable it.
 */
const Button = forwardRef(function Button(
  { variant = "primary", size = "md", loading = false, disabled, className, to, children, type = "button", ...rest },
  ref,
) {
  const classes = cn(
    "inline-flex items-center justify-center font-semibold rounded-lg transition-colors select-none",
    "disabled:opacity-60 disabled:cursor-not-allowed",
    VARIANTS[variant],
    variant !== "link" && SIZES[size],
    className,
  );
  if (to) {
    return (
      <Link ref={ref} to={to} className={classes} {...rest}>
        {children}
      </Link>
    );
  }
  return (
    <button ref={ref} type={type} className={classes} disabled={disabled || loading} aria-busy={loading || undefined} {...rest}>
      {loading && <Spinner />}
      {children}
    </button>
  );
});

export default Button;
