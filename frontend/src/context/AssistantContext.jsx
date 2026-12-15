import { createContext, useCallback, useContext, useMemo, useState } from "react";

// Global open/close state for the AI assistant panel, so any page can open it
// (optionally with a prefilled question, e.g. from a listing page).
const AssistantContext = createContext(null);

export function AssistantProvider({ children }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");

  const openAssistant = useCallback((prefill = "") => {
    setDraft(typeof prefill === "string" ? prefill : "");
    setOpen(true);
  }, []);
  const closeAssistant = useCallback(() => setOpen(false), []);

  const value = useMemo(() => ({ open, draft, setDraft, openAssistant, closeAssistant }), [open, draft, openAssistant, closeAssistant]);
  return <AssistantContext.Provider value={value}>{children}</AssistantContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export const useAssistant = () => useContext(AssistantContext);
