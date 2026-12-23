import { createContext, useCallback, useContext, useMemo, useState } from "react";

// Global open/close state for the AI assistant panel, so any page can open it
// (optionally with a prefilled question, e.g. from a listing page).
const AssistantContext = createContext(null);

export function AssistantProvider({ children }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  // Seller flows (Phase 2A): null = normal chat, "build" = AI Ad Builder, "help" = research → proposal.
  const [sellerMode, setSellerMode] = useState(null);
  const [sellerSession, setSellerSession] = useState(0); // bump to restart a flow

  const openAssistant = useCallback((prefill = "") => {
    setDraft(typeof prefill === "string" ? prefill : "");
    setSellerMode(null);
    setOpen(true);
  }, []);

  const openSeller = useCallback((mode) => {
    setSellerMode(mode);
    setSellerSession((n) => n + 1);
    setOpen(true);
  }, []);
  const closeAssistant = useCallback(() => setOpen(false), []);

  const value = useMemo(
    () => ({ open, draft, setDraft, openAssistant, closeAssistant, sellerMode, setSellerMode, sellerSession, openSeller }),
    [open, draft, openAssistant, closeAssistant, sellerMode, sellerSession, openSeller],
  );
  return <AssistantContext.Provider value={value}>{children}</AssistantContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export const useAssistant = () => useContext(AssistantContext);
