import { Link } from "react-router-dom";
import { useAssistant } from "../context/AssistantContext";
import { Badge, Icon } from "../components/ui";

const CHOICES = [
  {
    mode: "build",
    icon: "edit",
    title: "List it myself",
    body: "I know what I'm selling and what I want for it. Answer a few quick questions and preview your ad before it goes live.",
    points: ["One question at a time", "Live ad preview", "You choose when to publish"],
    cta: "Start my listing",
  },
  {
    mode: "help",
    icon: "sparkles",
    title: "Help me sell (AI)",
    badge: "Recommended",
    body: "Not sure what to ask for? Describe your item and our AI researches similar listings and live market prices to suggest a fair price.",
    points: ["Suggested price + range", "Reasons and sources", "Approve, adjust or retry (up to 3 times)"],
    cta: "Get a price suggestion",
  },
];

/** /sell: choose how to sell. Both paths run in the assistant panel; nothing publishes without the seller's click. */
function SellStart() {
  const { openSeller } = useAssistant();

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 sm:py-14">
      <div className="max-w-2xl">
        <h1 className="text-3xl font-extrabold tracking-tight text-fg sm:text-4xl">How would you like to sell?</h1>
        <p className="mt-2 text-lg text-muted">Either way, you'll see your ad before anyone else does. Nothing is published until you click <strong className="text-fg">Publish</strong>.</p>
      </div>

      <div className="mt-8 grid gap-5 md:grid-cols-2">
        {CHOICES.map((c) => (
          <button
            key={c.mode}
            type="button"
            onClick={() => openSeller(c.mode)}
            className="group relative flex flex-col rounded-2xl border-2 border-border bg-surface p-6 text-left shadow-card transition hover:-translate-y-0.5 hover:border-brand-500 hover:shadow-raised focus-visible:border-brand-500 sm:p-8"
          >
            {c.badge && <Badge tone="brand" className="absolute right-5 top-5">{c.badge}</Badge>}
            <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-50 text-brand-600 transition group-hover:bg-brand-600 group-hover:text-white dark:bg-brand-900/40 dark:text-brand-300">
              <Icon name={c.icon} size={28} />
            </span>
            <h2 className="mt-5 text-2xl font-bold text-fg">{c.title}</h2>
            <p className="mt-2 text-muted">{c.body}</p>
            <ul className="mt-5 space-y-2 text-sm text-fg">
              {c.points.map((p) => (
                <li key={p} className="flex items-center gap-2"><Icon name="check" size={16} className="text-success" />{p}</li>
              ))}
            </ul>
            <span className="mt-6 inline-flex items-center gap-2 font-semibold text-brand-600 dark:text-brand-400">
              {c.cta} <Icon name="arrowRight" size={18} className="transition group-hover:translate-x-1" />
            </span>
          </button>
        ))}
      </div>

      <p className="mt-8 text-center text-sm text-muted">
        Prefer a classic form? <Link to="/sell/form" className="font-semibold text-brand-600 hover:underline dark:text-brand-400">Fill it in yourself</Link>
      </p>
    </div>
  );
}

export default SellStart;
