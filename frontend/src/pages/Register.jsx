import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { obtainToken, register } from "../api/auth";
import { errorMessage } from "../api/listings";
import { useAuth } from "../context/AuthContext";
import { Button, Input, useToast } from "../components/ui";
import AuthLayout from "../components/AuthLayout";

function Register() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const toast = useToast();
  const [v, setV] = useState({ username: "", email: "", password: "", confirm: "" });
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  const next = params.get("next")?.startsWith("/") ? params.get("next") : "/";
  const set = (k) => (e) => setV((x) => ({ ...x, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    const errs = {};
    if (!/^[\w.@+-]{3,150}$/.test(v.username.trim())) errs.username = "3+ characters: letters, numbers and . @ + - _ only.";
    if (v.email && !/^\S+@\S+\.\S+$/.test(v.email)) errs.email = "Enter a valid email address.";
    if (v.password.length < 8) errs.password = "Use at least 8 characters.";
    if (v.confirm !== v.password) errs.confirm = "Passwords don't match.";
    setErrors(errs);
    if (Object.keys(errs).length) return;

    setBusy(true);
    setFormError("");
    try {
      await register({ username: v.username.trim(), password: v.password, email: v.email.trim() });
      login(await obtainToken(v.username.trim(), v.password), v.username.trim());
      toast.success("Account created. Welcome to DealFlow!");
      navigate(next, { replace: true });
    } catch (err) {
      setFormError(errorMessage(err, "Couldn't create your account."));
      setBusy(false);
    }
  };

  return (
    <AuthLayout
      title="Create your account"
      subtitle="Free forever. Start selling in a minute."
      footer={<>Already have an account? <Link to="/login" className="font-semibold text-brand-600 hover:underline dark:text-brand-400">Log in</Link></>}
    >
      <form onSubmit={submit} noValidate className="space-y-4">
        {formError && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm font-medium text-danger dark:bg-red-900/30">{formError}</p>}
        <Input label="Username" autoComplete="username" value={v.username} onChange={set("username")} error={errors.username} required autoFocus />
        <Input label="Email" type="email" autoComplete="email" value={v.email} onChange={set("email")} error={errors.email} hint="Optional. Buyers use it to contact you." />
        <Input label="Password" type="password" autoComplete="new-password" value={v.password} onChange={set("password")} error={errors.password} required />
        <Input label="Confirm password" type="password" autoComplete="new-password" value={v.confirm} onChange={set("confirm")} error={errors.confirm} required />
        <Button type="submit" size="lg" className="w-full" loading={busy}>Create account</Button>
      </form>
    </AuthLayout>
  );
}

export default Register;
