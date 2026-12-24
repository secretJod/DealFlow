import { cn } from "../../lib/cn";

function Card({ as = "div", className, padded = true, children, ...rest }) {
  const Tag = as;
  return (
    <Tag className={cn("bg-surface border border-border rounded-xl shadow-card", padded && "p-5 sm:p-6", className)} {...rest}>
      {children}
    </Tag>
  );
}

export default Card;
