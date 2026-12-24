import { useAuth } from "../context/AuthContext";
import GoogleSignInButton from "./GoogleSignInButton";
import { Icon, Spinner } from "./ui";

/** Protected route: waits for the silent session restore, then shows "Continue with Google" in place. */
function RequireAuth({ children }) {
  const { isAuthenticated, loading } = useAuth();
  if (loading) {
    return <div className="flex justify-center py-24"><Spinner /></div>;
  }
  if (!isAuthenticated) {
    return (
      <div className="mx-auto flex max-w-md flex-col items-center gap-5 px-4 py-20 text-center">
        <span className="flex h-14 w-14 items-center justify-center rounded-full bg-brand-50 text-brand-600 dark:bg-brand-900/40 dark:text-brand-300">
          <Icon name="user" size={26} />
        </span>
        <div>
          <h1 className="text-2xl font-semibold text-fg">Sign in to continue</h1>
          <p className="mt-2 text-sm text-muted">DealFlow uses your Google account. No new password to remember.</p>
        </div>
        <GoogleSignInButton />
      </div>
    );
  }
  return children;
}

export default RequireAuth;
