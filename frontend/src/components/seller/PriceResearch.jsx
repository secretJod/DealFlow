import { useEffect, useRef, useState } from "react";
import { MAX_RESEARCH_ATTEMPTS, researchPrice } from "../../api/seller";
import { errorMessage } from "../../api/listings";
import ProposalCard from "./ProposalCard";

const Bot = ({ children }) => <div className="w-fit max-w-[85%] rounded-2xl bg-surface-2 px-4 py-2.5 text-sm text-fg">{children}</div>;
const Chip = (props) => <button type="button" {...props} className="rounded-full border border-brand-200 bg-brand-50 px-3 py-1.5 text-sm font-medium text-brand-700 hover:bg-brand-100 disabled:opacity-50 dark:border-brand-800 dark:bg-brand-900/30 dark:text-brand-300" />;

/**
 * Research → proposal loop. Approve → onApprove(price). Reject → "Set my own price" or "Retry (N left)".
 * After 3 tries only self-pricing remains. The server enforces the cap too (429 research_limit).
 */
function PriceResearch({ draft, onApprove, onSelfPrice, setDraftId }) {
  const [rounds, setRounds] = useState([]); // [{ proposal, decision: null|"rejected"|"approved" }]
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [limit, setLimit] = useState(false);
  const [rejected, setRejected] = useState(false);
  const [extra, setExtra] = useState("");
  const started = useRef(false);
  const attempts = rounds.length;
  const left = MAX_RESEARCH_ATTEMPTS - attempts;

  const run = async (extraDetails) => {
    setLoading(true); setError(""); setRejected(false);
    try {
      const proposal = await researchPrice(draft, attempts + 1, { extraDetails });
      if (proposal.draft_id) setDraftId?.(proposal.draft_id);
      setRounds((r) => [...r, { proposal, decision: null }]);
      if (proposal.suggested_price == null) setRejected(true); // "not enough data": offer retry with details
    } catch (err) {
      if (err.response?.status === 429 || err.response?.data?.error?.code === "research_limit") setLimit(true);
      else setError(errorMessage(err, "The price research didn't finish. Try again, or set your own price."));
    } finally { setLoading(false); }
  };

  useEffect(() => { if (!started.current) { started.current = true; run(); } }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const decide = (decision) => setRounds((r) => r.map((x, i) => (i === r.length - 1 ? { ...x, decision } : x)));
  const outOfTries = limit || (rejected && left <= 0);

  return (
    <>
      {rounds.map(({ proposal, decision }, i) => (
        <div key={i} className="space-y-2">
          <ProposalCard proposal={proposal} decided={decision !== null} onApprove={() => { decide("approved"); onApprove(proposal.suggested_price); }} onReject={() => { decide("rejected"); setRejected(true); }} />
          {decision && <div className="ml-auto w-fit rounded-2xl bg-brand-600 px-4 py-2.5 text-sm text-white">{decision === "approved" ? `Approved ${proposal.suggested_price.toLocaleString("en-IN")}` : "Rejected"}</div>}
        </div>
      ))}
      {loading && (
        <Bot>
          <span className="flex items-center gap-2" role="status">
            <span className="flex gap-1">{[0, 1, 2].map((d) => <span key={d} className="h-2 w-2 animate-bounce rounded-full bg-brand-500" style={{ animationDelay: `${d * 120}ms` }} />)}</span>
            Researching similar listings and market prices…
          </span>
        </Bot>
      )}
      {error && !loading && (
        <div className="space-y-2"><p role="alert" className="text-sm text-danger">{error}</p>
          <div className="flex flex-wrap gap-2"><Chip onClick={() => run()}>Try again</Chip><Chip onClick={onSelfPrice}>Set my own price</Chip></div>
        </div>
      )}
      {(rejected || limit) && !loading && (
        <div className="space-y-2">
          <Bot>{outOfTries ? "You've used all 3 price checks for this listing. You can set your own price." : (rounds.at(-1)?.proposal.missing?.length ? `I need a bit more to estimate this: ${rounds.at(-1).proposal.missing.join(", ")}. Add it below and retry, or set your own price.` : "No problem. Set your own price, or add more detail (brand, age, accessories) and I'll research again.")}</Bot>
          {!outOfTries && (
            <input value={extra} onChange={(e) => setExtra(e.target.value)} placeholder="Optional: extra details for a better estimate" aria-label="Extra details for research"
              className="h-10 w-full rounded-xl border border-border bg-surface px-3 text-sm text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring/40" />
          )}
          <div className="flex flex-wrap gap-2" role="group" aria-label="What next">
            <Chip onClick={onSelfPrice}>Set my own price</Chip>
            {!outOfTries && <Chip onClick={() => { run(extra.trim()); setExtra(""); }}>Retry ({left} left)</Chip>}
          </div>
        </div>
      )}
    </>
  );
}

export default PriceResearch;
