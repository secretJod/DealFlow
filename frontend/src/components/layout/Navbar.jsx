import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import Button from "../ui/Button";
import Icon from "../ui/Icon";
import ThemeToggle from "./ThemeToggle";
import GoogleSignInButton from "../GoogleSignInButton";
import { cn } from "../../lib/cn";

export function Logo({ className }) {
  return (
    <Link to="/" className={cn("flex items-center gap-2 font-extrabold tracking-tight text-fg", className)} aria-label="DealFlow home">
      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-white">
        <Icon name="tag" size={18} />
      </span>
      <span className="text-xl">
        Deal<span className="text-brand-600 dark:text-brand-400">Flow</span>
      </span>
    </Link>
  );
}

const navLink = ({ isActive }) =>
  cn(
    "rounded-lg px-3 py-2 text-sm font-medium transition-colors",
    isActive ? "text-brand-700 bg-brand-50 dark:text-brand-300 dark:bg-brand-900/40" : "text-muted hover:text-fg hover:bg-surface-2",
  );

function UserMenu() {
  const { username, logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e) => !ref.current?.contains(e.target) && setOpen(false);
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="menu"
        aria-expanded={open}
        className="flex h-10 items-center gap-2 rounded-lg px-2 text-sm font-medium text-fg hover:bg-surface-2"
      >
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-100 text-brand-700 dark:bg-brand-900/60 dark:text-brand-200">
          {username ? username[0].toUpperCase() : <Icon name="user" size={16} />}
        </span>
        <span className="hidden max-w-[8rem] truncate lg:inline">{username || "Account"}</span>
      </button>
      {open && (
        <div role="menu" className="absolute right-0 mt-2 w-48 overflow-hidden rounded-xl border border-border bg-surface py-1 shadow-overlay animate-fade-in">
          <Link role="menuitem" to="/profile" onClick={() => setOpen(false)} className="flex items-center gap-2 px-4 py-2.5 text-sm hover:bg-surface-2">
            <Icon name="user" size={16} /> My listings
          </Link>
          <button
            role="menuitem"
            type="button"
            onClick={() => {
              setOpen(false);
              logout().then(() => navigate("/"));
            }}
            className="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm hover:bg-surface-2"
          >
            <Icon name="logout" size={16} /> Log out
          </button>
        </div>
      )}
    </div>
  );
}

/** onOpenAssistant: opens the AI assistant (wired to the slide-over panel in the chat PR). */
function Navbar({ onOpenAssistant }) {
  const { isAuthenticated } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();

  // Close the mobile menu on navigation.
  const [lastPath, setLastPath] = useState(location.pathname);
  if (lastPath !== location.pathname) {
    setLastPath(location.pathname);
    setMobileOpen(false);
  }

  return (
    <header className="sticky top-0 z-40 border-b border-border bg-surface/85 backdrop-blur supports-[backdrop-filter]:bg-surface/70">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-brand-600 focus:px-4 focus:py-2 focus:text-white">
        Skip to content
      </a>
      <nav aria-label="Main" className="mx-auto flex h-16 max-w-7xl items-center gap-4 px-4 sm:px-6 lg:px-8">
        <Logo />
        <div className="ml-6 hidden items-center gap-1 md:flex">
          <NavLink to="/" end className={navLink}>Browse</NavLink>
          <NavLink to="/how-it-works" className={navLink}>How it works</NavLink>
          {isAuthenticated && <NavLink to="/profile" className={navLink}>My listings</NavLink>}
        </div>

        <div className="ml-auto flex items-center gap-1 sm:gap-2">
          <div className="hidden sm:block">
            <Button variant="ghost" size="sm" onClick={onOpenAssistant}>
              <Icon name="sparkles" size={16} className="text-brand-600 dark:text-brand-400" />
              Ask AI
            </Button>
          </div>
          <ThemeToggle />
          {isAuthenticated ? (
            <>
              <div className="hidden sm:flex sm:gap-2">
                <Button to="/buy" size="sm" variant="secondary">
                  <Icon name="search" size={16} /> Buy
                </Button>
                <Button to="/sell" size="sm">
                  <Icon name="plus" size={16} /> Sell
                </Button>
              </div>
              <div className="hidden md:block"><UserMenu /></div>
            </>
          ) : (
            <div className="hidden items-center md:flex">
              <GoogleSignInButton size="medium" />
            </div>
          )}
          <button
            type="button"
            className="inline-flex h-10 w-10 items-center justify-center rounded-lg text-fg hover:bg-surface-2 md:hidden"
            aria-label={mobileOpen ? "Close menu" : "Open menu"}
            aria-expanded={mobileOpen}
            aria-controls="mobile-menu"
            onClick={() => setMobileOpen((o) => !o)}
          >
            <Icon name={mobileOpen ? "x" : "menu"} />
          </button>
        </div>
      </nav>

      {mobileOpen && (
        <MobileMenu isAuthenticated={isAuthenticated} onOpenAssistant={() => { setMobileOpen(false); onOpenAssistant?.(); }} />
      )}
    </header>
  );
}

function MobileMenu({ isAuthenticated, onOpenAssistant }) {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const item = "flex items-center gap-3 rounded-lg px-3 py-3 text-base font-medium text-fg hover:bg-surface-2";
  return (
    <div id="mobile-menu" className="border-t border-border bg-surface px-4 pb-4 pt-2 md:hidden animate-fade-in">
      <Link to="/" className={item}><Icon name="search" size={18} /> Browse</Link>
      <Link to="/how-it-works" className={item}><Icon name="sparkles" size={18} /> How it works</Link>
      <button type="button" onClick={onOpenAssistant} className={cn(item, "w-full text-left")}>
        <Icon name="sparkles" size={18} className="text-brand-600 dark:text-brand-400" /> Ask AI assistant
      </button>
      {isAuthenticated ? (
        <>
          <Link to="/buy" className={item}><Icon name="search" size={18} /> Find me a deal</Link>
          <Link to="/sell" className={item}><Icon name="plus" size={18} /> Sell something</Link>
          <Link to="/profile" className={item}><Icon name="user" size={18} /> My listings</Link>
          <button type="button" onClick={() => logout().then(() => navigate("/"))} className={cn(item, "w-full text-left")}>
            <Icon name="logout" size={18} /> Log out
          </button>
        </>
      ) : (
        <div className="mt-2 flex justify-center">
          <GoogleSignInButton />
        </div>
      )}
    </div>
  );
}

export default Navbar;
