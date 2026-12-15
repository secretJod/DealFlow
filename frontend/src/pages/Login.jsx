import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { obtainToken } from "../api/auth";
import { useAuth } from "../context/AuthContext";
import { Button, Input, useToast } from "../components/ui";
import AuthLayout from "../components/AuthLayout";

function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const toast = useToast();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const next = params.get("next")?.startsWith("/") ? params.get("next") : "/";

  const submit = async (e) => {
    e.preventDefault();
    if (!username.trim() || !password) return setError("Enter your username and password.");
    setBusy(true);
    setError("");
    try {
      login(await obtainToken(username.trim(), password), username.trim());
      toast.success(`Welcome back, ${username.trim()}!`);
      navigate(next, { replace: true });
    } catch (err) {
      setError(
        err.response?.status === 401 ? "That username and password don't match." : !err.response ? "Can't reach the server. Please try again." : "Login failed. Please try again.",
      );
      setBusy(false);
    }
  };

  return (
    <AuthLayout
      title="Welcome back"
      subtitle="Log in to sell, manage your listings and chat with the assistant."
      footer={<>New to DealFlow? <Link to={`/register${next !== "/" ? `?next=${encodeURIComponent(next)}` : ""}`} className="font-semibold text-brand-600 hover:underline dark:text-brand-400">Create an account</Link></>}
    >
      <form onSubmit={submit} noValidate className="space-y-4">
        {error && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm font-medium text-danger dark:bg-red-900/30">{error}</p>}
        <Input label="Username" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} autoFocus required />
        <Input label="Password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        <Button type="submit" size="lg" className="w-full" loading={busy}>Log in</Button>
      </form>

      {/* ── GOOGLE SIGN-IN SLOT ─────────────────────────────────────────────
          The client is adding "Sign in with Google" on feat/google-auth-guide.
          Render the <GoogleLogin /> button here, inside #google-signin-slot.
          (GoogleOAuthProvider wraps <App /> in src/main.jsx.)
          The "or" divider appears automatically once the slot has a child. */}
      <div className="mt-6 hidden has-[#google-signin-slot>*]:block">
        <div className="relative my-4 flex items-center" aria-hidden="true">
          <span className="h-px flex-1 bg-border" />
          <span className="px-3 text-xs uppercase tracking-wide text-muted">or</span>
          <span className="h-px flex-1 bg-border" />
        </div>
        <div id="google-signin-slot" data-slot="google-signin" className="flex justify-center" />
      </div>
      {/* ── END GOOGLE SIGN-IN SLOT ────────────────────────────────────────── */}
    </AuthLayout>
  );
}

export default Login;
