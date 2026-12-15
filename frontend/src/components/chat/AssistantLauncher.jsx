import { lazy, Suspense, useState } from "react";
import { useAssistant } from "../../context/AssistantContext";
import Icon from "../ui/Icon";

// The panel's code loads on first open, keeping it off the critical path.
const AssistantPanel = lazy(() => import("./AssistantPanel"));

/** Floating "Ask AI" button on every page + the lazily-loaded slide-over panel. */
function AssistantLauncher() {
  const { open, openAssistant } = useAssistant();
  const [everOpened, setEverOpened] = useState(false);
  if (open && !everOpened) setEverOpened(true);

  return (
    <>
      {/* Stays mounted while the panel is open so focus can return to it on close. */}
      {(
        <button
          type="button"
          onClick={() => openAssistant()}
          aria-label="Open AI assistant"
          aria-expanded={open}
          tabIndex={open ? -1 : 0}
          className="fixed bottom-5 right-5 z-40 flex h-14 items-center gap-2 rounded-full bg-brand-600 px-5 font-semibold text-white shadow-overlay transition hover:bg-brand-700 hover:shadow-raised active:scale-95"
        >
          <Icon name="sparkles" size={20} />
          <span className="hidden sm:inline">Ask AI</span>
        </button>
      )}
      {everOpened && (
        <Suspense fallback={null}>
          <AssistantPanel />
        </Suspense>
      )}
    </>
  );
}

export default AssistantLauncher;
