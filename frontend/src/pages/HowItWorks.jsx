import { useEffect } from "react";
import { Link } from "react-router-dom";
import { useAssistant } from "../context/AssistantContext";

// Diagram follows the Architect-checked mermaid in issue #239 (ai_service/multiagent/supervisor.py,
// buyer/graph.py). Copy from Docs-Perf, Docs/demo/how-it-works-copy.md (PR #241).
const SELLER_STEPS = [
  "Understand",
  "Ask required details",
  "Confirm details",
  "Market lookup",
  "Web research (only if needed)",
  "Price",
  "Write ad",
  "Preview",
  "Publish",
];
const BUYER_STEPS = ["Budget & needs", "Search listings", "Market price (reference only)", "Rank deals", "Refine"];

const TITLE = "How DealFlow works: sell and buy with AI";
const DESCRIPTION =
  "DealFlow's AI agents help you price and publish a used item, or find the best deals within your budget, in one conversation.";

function Pipeline({ title, steps, loop }) {
  return (
    <div className="rounded-2xl border border-border bg-surface p-4">
      <h3 className="text-sm font-bold text-fg">{title}</h3>
      <ol className="mt-3 flex flex-wrap items-center gap-2 text-xs" aria-label={`${title} steps`}>
        {steps.map((s, i) => (
          <li key={s} className="flex items-center gap-2">
            <span className="rounded-lg bg-brand-50 px-2.5 py-1.5 font-semibold text-brand-700 dark:bg-brand-900/40 dark:text-brand-300">{s}</span>
            {i < steps.length - 1 && <span aria-hidden="true" className="text-muted">→</span>}
          </li>
        ))}
      </ol>
      {loop && <p className="mt-2 text-xs font-semibold text-brand-700 dark:text-brand-300">↺ {loop}</p>}
    </div>
  );
}

function Card({ title, text, img, alt, cta }) {
  return (
    <article className="flex flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-card">
      <img src={img} alt={alt} loading="lazy" decoding="async" width="960" height="600" className="aspect-[16/10] w-full object-cover object-top" />
      <div className="flex flex-1 flex-col p-4">
        <h3 className="font-bold text-fg">{title}</h3>
        <p className="mt-1 flex-1 text-sm text-muted">{text}</p>
        <div className="mt-4">{cta}</div>
      </div>
    </article>
  );
}

const btn = "inline-flex items-center rounded-xl bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700";

function useMeta() {
  useEffect(() => {
    const prevTitle = document.title;
    document.title = TITLE;
    let meta = document.querySelector('meta[name="description"]');
    const prevDesc = meta?.getAttribute("content");
    if (!meta) {
      meta = document.createElement("meta");
      meta.name = "description";
      document.head.appendChild(meta);
    }
    meta.setAttribute("content", DESCRIPTION);
    return () => {
      document.title = prevTitle;
      if (prevDesc != null) meta.setAttribute("content", prevDesc);
    };
  }, []);
}

export default function HowItWorks() {
  const { openAssistant } = useAssistant();
  useMeta();

  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6 lg:px-8">
      <header className="max-w-2xl">
        <h1 className="text-3xl font-extrabold tracking-tight text-fg sm:text-4xl">Sell and buy with AI, in one conversation</h1>
        <p className="mt-2 text-muted">
          Tell DealFlow what you have or what you want, in English or Hinglish. Our AI agents research real market prices,
          ask only what matters, and do the busywork. You stay in control of every step.
        </p>
      </header>

      <section aria-labelledby="demo-h" className="mt-10">
        <h2 id="demo-h" className="text-xl font-bold text-fg">Watch the 2-minute demo</h2>
        <video
          className="mt-4 w-full rounded-2xl border border-border bg-black shadow-raised"
          aria-label="DealFlow demo video"
          controls
          playsInline
          preload="none"
          poster="/demo/poster.jpg"
          width="1280"
          height="800"
        >
          <source src="/demo/dealflow-demo.mp4" type="video/mp4" />
          Your browser can't play this video.
        </video>
        <p className="mt-2 text-sm text-muted">
          Recorded on a test build with live AI and web search. The listings and photos in the demo are test data.
        </p>
      </section>

      <section aria-labelledby="agents-h" className="mt-12">
        <h2 id="agents-h" className="text-xl font-bold text-fg">One supervisor, specialised agents</h2>
        <p className="mt-1 text-sm text-muted">
          For selling and buying, a supervisor sends each step to the right specialised agent. A moderation check runs first on every message.
        </p>
        <div className="mt-4 flex justify-center">
          <span className="rounded-xl bg-fg px-4 py-2 text-center text-sm font-bold text-bg">
            Supervisor<span className="block text-xs font-normal">moderation runs first</span>
          </span>
        </div>
        <div aria-hidden="true" className="my-2 text-center text-muted">sell ↙ ↘ buy</div>
        <div className="grid gap-4 md:grid-cols-2">
          <Pipeline title="Seller agent" steps={SELLER_STEPS} />
          <Pipeline title="Buyer deal agent" steps={BUYER_STEPS} loop="Refine loops back to Budget & needs" />
        </div>
        <div className="mt-4 rounded-2xl border border-dashed border-border p-4 text-sm">
          <h3 className="font-bold text-fg">Help assistant</h3>
          <p className="mt-1 text-muted">A separate chat, outside the supervisor, for questions about buying, selling or using DealFlow.</p>
        </div>
        <p className="mt-4 text-sm text-muted">
          Prices come from our market database first. If there isn't enough recent data, the agent searches the web live. Every price
          is shown with clickable sources and dates, and new-item prices are used only as a reference. Market prices are shown for
          reference and are never listed for sale. Nothing is published until you click Publish.
        </p>
      </section>

      <section aria-labelledby="try-h" className="mt-12">
        <h2 id="try-h" className="text-xl font-bold text-fg">Try it</h2>
        <div className="mt-4 grid gap-6 md:grid-cols-3">
          <Card
            title="Sell with AI"
            text="Describe your item in your own words. The agent first confirms your item's details, then checks real market prices and suggests a price with reasons and clickable, dated sources. It then writes the ad for you, and you publish when you're ready."
            img="/demo/seller-price-with-sources.jpg"
            alt="AI price proposal with reasons and source links"
            cta={<Link to="/sell" className={btn}>Sell with AI →</Link>}
          />
          <Card
            title="Buy with AI"
            text="Tell us your budget and what you need. The deal agent finds listings on DealFlow, compares them with market prices (shown only as a reference), ranks the best deals and explains each pick. Refine with one tap, for example “Cheaper” or “Only Mumbai”."
            img="/demo/buyer-deals.jpg"
            alt="Ranked deal cards within the buyer's budget"
            cta={<Link to="/buy" className={btn}>Find deals →</Link>}
          />
          <Card
            title="Help / ask anything"
            text="Not sure where to start? Open the help assistant, a separate chat from the selling and buying agents, and ask anything about buying, selling or using DealFlow."
            img="/demo/seller-published.jpg"
            alt="Ad published from the conversation"
            cta={<button type="button" onClick={() => openAssistant()} className={btn}>Open assistant →</button>}
          />
        </div>
      </section>

      <p className="mt-12 border-t border-border pt-4 text-xs text-muted">
        Demo listings shown on this page are test data. AI suggestions can be wrong: always check the price and details before you publish or buy.
      </p>
    </div>
  );
}
