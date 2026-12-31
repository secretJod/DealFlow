import { useState } from "react";
import { GoogleLogin } from "@react-oauth/google";
import { useAuth } from "../context/AuthContext";
import { GOOGLE_CLIENT_ID, GOOGLE_MOCK } from "../lib/googleAuth";
import { Button } from "./ui";
import { useToast } from "./ui/Toast";

/**
 * "Continue with Google" (ADR 0004). Google renders its own button (branding rules);
 * the ID token goes straight to POST /api/auth/google/, never decoded here.
 * Without VITE_GOOGLE_CLIENT_ID: a mock button when VITE_GOOGLE_MOCK=true (dev/tests), else disabled.
 */
function GoogleSignInButton({ onSignedIn, size = "large", text = "continue_with" }) {
  const { loginWithGoogle } = useAuth();
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  const signIn = async (credential) => {
    setBusy(true);
    try {
      const user = await loginWithGoogle(credential);
      onSignedIn?.(user);
    } catch (err) {
      const status = err.response?.status;
      const code = err.response?.data?.error?.code;
      toast.error(
        status === 429 ? "Too many sign-in attempts. Try again in a minute."
          : code === "email_unverified" ? "Your Google email isn't verified yet. Verify it with Google, then try again."
            : code === "account_disabled" ? "This account is disabled. Contact support."
              : "Google sign-in failed. Please try again.",
      );
    } finally {
      setBusy(false);
    }
  };

  if (!GOOGLE_CLIENT_ID) {
    return (
      <Button
        variant="secondary"
        size={size === "large" ? "md" : "sm"}
        disabled={!GOOGLE_MOCK || busy}
        title={GOOGLE_MOCK ? "Mock Google sign-in (dev)" : "Google sign-in is not configured yet"}
        onClick={() => signIn("mock-google-credential")}
      >
        Continue with Google
      </Button>
    );
  }

  return (
    <GoogleLogin
      onSuccess={(res) => signIn(res.credential)}
      onError={() => toast.error("Google sign-in was cancelled or blocked.")}
      size={size}
      text={text}
      shape="pill"
      useOneTap={false}
    />
  );
}

export default GoogleSignInButton;
