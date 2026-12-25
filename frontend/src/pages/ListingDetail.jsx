import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { getListing, errorMessage } from "../api/listings";
import { mediaUrl } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useAssistant } from "../context/AssistantContext";
import { formatPrice, timeAgo } from "../lib/format";
import { Badge, Button, Card, EmptyState, Icon, Skeleton } from "../components/ui";
import ConfirmDelete from "../components/ConfirmDelete";
import ContactReveal from "../components/ContactReveal";
import { contactFlags } from "../api/seller";

function ListingDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { username } = useAuth();
  const { openAssistant } = useAssistant();
  const [state, setState] = useState({ status: "loading", listing: null, error: "" });
  const [confirming, setConfirming] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    getListing(id, { signal: controller.signal })
      .then((listing) => {
        setState({ status: "ready", listing, error: "" });
        document.title = `${listing.title} · DealFlow`;
      })
      .catch((err) => {
        if (err.name === "CanceledError") return;
        setState({ status: err.response?.status === 404 ? "notfound" : "error", listing: null, error: errorMessage(err) });
      });
    return () => {
      controller.abort();
      document.title = "DealFlow · Buy and sell locally";
    };
  }, [id]);

  if (state.status === "loading") return <DetailSkeleton />;
  if (state.status !== "ready") {
    return (
      <div className="mx-auto max-w-3xl px-4 py-16">
        <EmptyState
          tone={state.status === "notfound" ? "neutral" : "danger"}
          icon={state.status === "notfound" ? "search" : "alert"}
          title={state.status === "notfound" ? "This listing isn't available" : "Couldn't load this listing"}
          description={state.status === "notfound" ? "It may have been sold or removed by the seller." : state.error}
          action={<Button to="/">Browse listings</Button>}
        />
      </div>
    );
  }

  const l = state.listing;
  const img = l.image_url || l.image;
  const isOwner = Boolean(username) && l.owner === username;
  const contactHref = l.seller_email
    ? `mailto:${l.seller_email}?subject=${encodeURIComponent(`Interested in ${l.title} (DealFlow)`)}&body=${encodeURIComponent(
        `Hi ${l.owner || "there"}, I saw your listing "${l.title}" on DealFlow for ${formatPrice(l.price)}. Is it still available?`,
      )}`
    : null;

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
      <nav aria-label="Breadcrumb" className="mb-4 flex items-center gap-1 text-sm text-muted">
        <Link to="/" className="hover:text-fg">Browse</Link>
        {l.category && (
          <>
            <Icon name="chevronRight" size={14} />
            <Link to={`/?category=${encodeURIComponent(l.category)}`} className="hover:text-fg">{l.category}</Link>
          </>
        )}
        <Icon name="chevronRight" size={14} />
        <span className="truncate text-fg" aria-current="page">{l.title}</span>
      </nav>

      <div className="grid gap-8 lg:grid-cols-[1fr_24rem]">
        <div className="space-y-6">
          <div className="overflow-hidden rounded-2xl border border-border bg-surface-2">
            {img ? (
              <img src={mediaUrl(img)} alt={l.title} className="aspect-[4/3] w-full object-cover" fetchPriority="high" />
            ) : (
              <div className="flex aspect-[4/3] items-center justify-center text-muted"><Icon name="image" size={48} strokeWidth={1.5} /></div>
            )}
          </div>
          <Card>
            <h2 className="text-lg font-semibold text-fg">Description</h2>
            <p className="mt-3 whitespace-pre-wrap leading-relaxed text-muted">{l.description || "No description provided."}</p>
          </Card>
        </div>

        <div className="space-y-4 lg:sticky lg:top-20 lg:self-start">
          <Card>
            <div className="flex flex-wrap gap-2">
              {l.category && <Badge tone="brand">{l.category}</Badge>}
              {l.created_at && <Badge>Posted {timeAgo(l.created_at)}</Badge>}
            </div>
            <h1 className="mt-3 text-2xl font-bold leading-tight text-fg">{l.title}</h1>
            <p className="mt-2 text-3xl font-extrabold text-brand-600 dark:text-brand-400">{formatPrice(l.price)}</p>
            <p className="mt-3 flex items-center gap-1.5 text-sm text-muted"><Icon name="pin" size={16} /> {l.location || "Location not given"}</p>

            <div className="mt-6 space-y-2">
              {isOwner ? (
                <>
                  <Button to={`/listings/${l.id}/edit`} className="w-full"><Icon name="edit" size={16} /> Edit listing</Button>
                  <Button variant="secondary" className="w-full text-danger" onClick={() => setConfirming(true)}>
                    <Icon name="trash" size={16} /> Delete
                  </Button>
                </>
              ) : (
                <>
                  <ContactReveal listing={l} />
                  {contactHref && (
                    <Button size="lg" variant={contactFlags(l).phone || contactFlags(l).whatsapp ? "secondary" : "primary"} className="w-full" onClick={() => window.location.assign(contactHref)}>
                      <Icon name="mail" size={18} /> Email seller
                    </Button>
                  )}
                  {!contactHref && !contactFlags(l).phone && !contactFlags(l).whatsapp && (
                    <p className="text-sm text-muted">The seller hasn't shared contact details.</p>
                  )}
                </>
              )}
              {!isOwner && (
                <Button variant="secondary" className="w-full" onClick={() => openAssistant(`Is "${l.title}" at ${formatPrice(l.price)} in ${l.location || "my city"} a fair price? Show me similar listings.`)}>
                  <Icon name="sparkles" size={16} className="text-brand-600 dark:text-brand-400" /> Ask AI about this listing
                </Button>
              )}
            </div>
          </Card>

          {l.owner && (
            <Card className="flex items-center gap-3">
              <span className="flex h-11 w-11 items-center justify-center rounded-full bg-brand-100 text-lg font-bold text-brand-700 dark:bg-brand-900/60 dark:text-brand-200">
                {String(l.owner)[0].toUpperCase()}
              </span>
              <div>
                <p className="text-xs text-muted">Seller</p>
                <p className="font-semibold text-fg">{isOwner ? "You" : l.owner}</p>
              </div>
            </Card>
          )}

          <Card className="bg-surface-2 shadow-none">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-fg"><Icon name="info" size={16} /> Stay safe</h2>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-muted">
              <li>Meet in a public place.</li>
              <li>Inspect the item before you pay.</li>
              <li>Never pay in advance to a stranger.</li>
            </ul>
          </Card>
        </div>
      </div>

      {confirming && (
        <ConfirmDelete listing={l} onClose={() => setConfirming(false)} onDeleted={() => navigate("/profile", { replace: true })} />
      )}
    </div>
  );
}

function DetailSkeleton() {
  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8" aria-busy="true" aria-label="Loading listing">
      <Skeleton className="mb-4 h-4 w-48" />
      <div className="grid gap-8 lg:grid-cols-[1fr_24rem]">
        <Skeleton className="aspect-[4/3] w-full rounded-2xl" />
        <div className="space-y-3 rounded-xl border border-border bg-surface p-6">
          <Skeleton className="h-5 w-24" />
          <Skeleton className="h-7 w-full" />
          <Skeleton className="h-9 w-40" />
          <Skeleton className="h-11 w-full" />
        </div>
      </div>
    </div>
  );
}

export default ListingDetail;
