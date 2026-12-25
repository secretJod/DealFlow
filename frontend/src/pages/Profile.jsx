import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getMyListings, errorMessage } from "../api/listings";
import { mediaUrl } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { formatPrice, timeAgo } from "../lib/format";
import { Badge, Button, EmptyState, Icon, Skeleton } from "../components/ui";
import ConfirmDelete from "../components/ConfirmDelete";

function Profile() {
  const { username, logout } = useAuth();
  const [state, setState] = useState({ status: "loading", items: [], error: "" });
  const [reload, setReload] = useState(0);
  const [toDelete, setToDelete] = useState(null);

  useEffect(() => {
    const controller = new AbortController();
    getMyListings(username, { signal: controller.signal })
      .then((items) => setState({ status: "ready", items, error: "" }))
      .catch((err) => {
        if (err.name === "CanceledError") return;
        if (err.response?.status === 401) return logout();
        setState({ status: "error", items: [], error: errorMessage(err, "We couldn't load your listings.") });
      });
    return () => controller.abort();
  }, [username, logout, reload]);

  const total = state.items.reduce((sum, l) => sum + (Number(l.price) || 0), 0);

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6 sm:py-10">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <span className="flex h-14 w-14 items-center justify-center rounded-full bg-brand-600 text-2xl font-bold text-white">
            {username ? username[0].toUpperCase() : <Icon name="user" />}
          </span>
          <div>
            <h1 className="text-2xl font-bold text-fg">{username ? `Hi, ${username}` : "My listings"}</h1>
            <p className="text-sm text-muted">
              {state.status === "ready" ? `${state.items.length} active listing${state.items.length === 1 ? "" : "s"} · ${formatPrice(total)} total` : "Manage what you're selling"}
            </p>
          </div>
        </div>
        <Button to="/sell"><Icon name="plus" size={16} /> New listing</Button>
      </div>

      <div className="mt-8">
        {state.status === "loading" && (
          <ul className="space-y-3" aria-busy="true" aria-label="Loading your listings">
            {[0, 1, 2].map((i) => <li key={i}><Skeleton className="h-28 w-full rounded-xl" /></li>)}
          </ul>
        )}
        {state.status === "error" && (
          <EmptyState tone="danger" icon="alert" title="Something went wrong" description={state.error}
            action={<Button onClick={() => { setState((s) => ({ ...s, status: "loading" })); setReload((r) => r + 1); }}>Try again</Button>} />
        )}
        {state.status === "ready" && state.items.length === 0 && (
          <EmptyState icon="tag" title="You haven't listed anything yet" description="Turn things you don't use into cash. It only takes a minute."
            action={<Button to="/sell"><Icon name="plus" size={16} /> Post your first listing</Button>} />
        )}
        {state.status === "ready" && state.items.length > 0 && (
          <ul className="space-y-3">
            {state.items.map((l) => {
              const img = l.image_url || l.image;
              return (
                <li key={l.id} className="flex flex-col gap-4 rounded-xl border border-border bg-surface p-3 shadow-card sm:flex-row sm:items-center">
                  <Link to={`/listings/${l.id}`} className="flex min-w-0 flex-1 items-center gap-4 rounded-lg">
                    <div className="h-20 w-24 shrink-0 overflow-hidden rounded-lg bg-surface-2">
                      {img ? <img src={mediaUrl(img)} alt="" loading="lazy" className="h-full w-full object-cover" /> :
                        <div className="flex h-full items-center justify-center text-muted"><Icon name="image" /></div>}
                    </div>
                    <div className="min-w-0">
                      <p className="truncate font-semibold text-fg hover:text-brand-600 dark:hover:text-brand-400">{l.title}</p>
                      <p className="font-bold text-brand-600 dark:text-brand-400">{formatPrice(l.price)}</p>
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted">
                        {l.category && <Badge>{l.category}</Badge>}
                        <span className="flex items-center gap-1"><Icon name="pin" size={12} />{l.location}</span>
                        {l.created_at && <span>· {timeAgo(l.created_at)}</span>}
                      </div>
                    </div>
                  </Link>
                  <div className="flex gap-2 sm:shrink-0">
                    <Button variant="secondary" size="sm" to={`/listings/${l.id}/edit`} aria-label={`Edit ${l.title}`} className="flex-1 sm:flex-none">
                      <Icon name="edit" size={16} /> Edit
                    </Button>
                    <Button variant="secondary" size="sm" onClick={() => setToDelete(l)} aria-label={`Delete ${l.title}`} className="flex-1 text-danger sm:flex-none">
                      <Icon name="trash" size={16} /> Delete
                    </Button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {toDelete && (
        <ConfirmDelete
          listing={toDelete}
          onClose={() => setToDelete(null)}
          onDeleted={(id) => { setToDelete(null); setState((s) => ({ ...s, items: s.items.filter((x) => x.id !== id) })); }}
        />
      )}
    </div>
  );
}

export default Profile;
