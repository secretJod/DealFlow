import { Link } from "react-router-dom";
import { mediaUrl } from "../api/client";
import { formatPrice, timeAgo } from "../lib/format";
import { cn } from "../lib/cn";
import Badge from "./ui/Badge";
import Icon from "./ui/Icon";
import Skeleton from "./ui/Skeleton";

/** Grid card for a listing. The whole card links to /listings/:id. */
function ListingCard({ listing, className, priority = false }) {
  const img = listing.image_url || listing.image;
  return (
    <Link
      to={`/listings/${listing.id}`}
      className={cn(
        "group flex flex-col overflow-hidden rounded-xl border border-border bg-surface shadow-card transition",
        "hover:-translate-y-0.5 hover:shadow-raised focus-visible:-translate-y-0.5",
        className,
      )}
    >
      <div className="relative aspect-[4/3] overflow-hidden bg-surface-2">
        {img ? (
          <img
            src={mediaUrl(img)}
            alt=""
            loading={priority ? "eager" : "lazy"}
            decoding="async"
            className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105"
          />
        ) : (
          <div className="flex h-full items-center justify-center text-muted">
            <Icon name="image" size={32} strokeWidth={1.5} />
          </div>
        )}
        {listing.category && (
          <Badge tone="neutral" className="absolute left-2 top-2 bg-surface/90 backdrop-blur text-fg">
            {listing.category}
          </Badge>
        )}
      </div>
      <div className="flex flex-1 flex-col gap-1 p-4">
        <p className="text-lg font-bold text-fg">{formatPrice(listing.price)}</p>
        <h3 className="line-clamp-2 text-sm font-medium text-fg group-hover:text-brand-600 dark:group-hover:text-brand-400">
          {listing.title}
        </h3>
        <div className="mt-auto flex items-center justify-between gap-2 pt-2 text-xs text-muted">
          <span className="flex min-w-0 items-center gap-1">
            <Icon name="pin" size={14} className="shrink-0" />
            <span className="truncate">{listing.location || "-"}</span>
          </span>
          {listing.created_at && <span className="shrink-0">{timeAgo(listing.created_at)}</span>}
        </div>
      </div>
    </Link>
  );
}

export function ListingCardSkeleton() {
  return (
    <div className="overflow-hidden rounded-xl border border-border bg-surface">
      <Skeleton className="aspect-[4/3] rounded-none" />
      <div className="space-y-2 p-4">
        <Skeleton className="h-5 w-24" />
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-3 w-1/2" />
      </div>
    </div>
  );
}

export default ListingCard;
