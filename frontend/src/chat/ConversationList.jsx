function timeAgo(iso) {
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (!Number.isFinite(s)) return "";
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return new Date(iso).toLocaleDateString();
}

function ConversationList({ conversations, activeId, onSelect, onNew }) {
  return (
    <aside className="w-full md:w-64 border-b md:border-b-0 md:border-r bg-white flex flex-col max-h-48 md:max-h-none">
      <div className="p-3 border-b">
        <button
          type="button"
          onClick={onNew}
          className="w-full bg-teal-900 text-white font-semibold py-2 rounded-lg hover:bg-teal-800"
        >
          + New chat
        </button>
      </div>
      <nav aria-label="Past conversations" className="flex-1 overflow-y-auto">
        {conversations.length === 0 && (
          <p className="p-4 text-sm text-gray-400">No past conversations yet.</p>
        )}
        {conversations.map((c) => (
          <button
            key={c.id}
            type="button"
            onClick={() => onSelect(c.id)}
            aria-current={c.id === activeId ? "true" : undefined}
            className={`w-full text-left px-4 py-3 border-b border-gray-50 hover:bg-teal-50 ${
              c.id === activeId ? "bg-teal-50 border-l-4 border-l-teal-900" : ""
            }`}
          >
            <p className="font-medium text-sm text-gray-800 truncate">{c.title || "Untitled chat"}</p>
            {c.last_message && <p className="text-xs text-gray-500 truncate">{c.last_message}</p>}
            <p className="text-[11px] text-gray-400 mt-0.5">{timeAgo(c.updated_at)}</p>
          </button>
        ))}
      </nav>
    </aside>
  );
}

export default ConversationList;
