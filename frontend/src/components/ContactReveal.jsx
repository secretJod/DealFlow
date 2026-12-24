import { useState } from "react";
import { contactFlags, formatPhone, revealContact } from "../api/seller";
import { chatErrorMessage } from "../api/chat";
import { useAuth } from "../context/AuthContext";
import { Button, Icon } from "./ui";
import GoogleSignInButton from "./GoogleSignInButton";

/**
 * "Show number" + "Chat on WhatsApp". Hidden unless the seller consented (has_phone / has_whatsapp).
 * Numbers are fetched only on click, from a logged-in, throttled endpoint.
 */
function ContactReveal({ listing }) {
  const { isAuthenticated } = useAuth();
  const flags = contactFlags(listing);
  const [contact, setContact] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  if (!flags.phone && !flags.whatsapp) return null;

  const fetchContact = async () => {
    if (contact) return contact;
    setLoading(true); setError("");
    try { const c = await revealContact(listing.id); setContact(c); return c; }
    catch (err) {
      const s = err.response?.status;
      setError(s === 403 || s === 404 ? "The seller has hidden their number." : chatErrorMessage(err));
      return null;
    } finally { setLoading(false); }
  };
  const openWhatsApp = async () => {
    const c = await fetchContact();
    if (!c?.whatsapp) return;
    const text = encodeURIComponent(`Hi! I'm interested in "${listing.title}" on DealFlow.`);
    window.open(`${c.whatsapp_url || `https://wa.me/${c.whatsapp.replace(/\D/g, "")}`}?text=${text}`, "_blank", "noopener");
  };

  if (!isAuthenticated) {
    return (
      <div className="flex flex-col items-center gap-2 rounded-lg border border-border p-3 text-center">
        <p className="text-sm text-muted">Sign in to see the seller's number</p>
        <GoogleSignInButton />
      </div>
    );
  }
  return (
    <div className="space-y-2">
      {flags.phone && (contact?.phone ? (
        <a href={`tel:${contact.phone}`} className="flex h-12 w-full items-center justify-center gap-2 rounded-lg border border-border bg-surface text-lg font-bold text-fg">
          📞 {formatPhone(contact.phone)}
        </a>
      ) : (
        <Button size="lg" variant="secondary" className="w-full" loading={loading} onClick={fetchContact}>📞 Show number</Button>
      ))}
      {flags.whatsapp && (
        <Button size="lg" className="w-full !bg-[#1f9d55] hover:!bg-[#178a49]" onClick={openWhatsApp} disabled={loading}>
          <Icon name="chat" size={18} /> Chat on WhatsApp
        </Button>
      )}
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    </div>
  );
}

export default ContactReveal;
