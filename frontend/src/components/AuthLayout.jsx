import { Link } from "react-router-dom";
import { Card, Icon } from "./ui";

function AuthLayout({ title, subtitle, children, footer }) {
  return (
    <div className="flex min-h-[calc(100vh-4rem)] items-center justify-center bg-gradient-to-b from-brand-50 to-bg px-4 py-10 dark:from-brand-900/20">
      <div className="w-full max-w-md">
        <Link to="/" className="mx-auto mb-6 flex w-fit items-center gap-2 font-extrabold text-fg" aria-label="DealFlow home">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-600 text-white"><Icon name="tag" size={18} /></span>
          <span className="text-xl">Deal<span className="text-brand-600 dark:text-brand-400">Flow</span></span>
        </Link>
        <Card className="p-6 sm:p-8">
          <h1 className="text-2xl font-bold tracking-tight text-fg">{title}</h1>
          {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
          <div className="mt-6">{children}</div>
        </Card>
        {footer && <p className="mt-6 text-center text-sm text-muted">{footer}</p>}
      </div>
    </div>
  );
}

export default AuthLayout;
