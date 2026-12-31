# /how-it-works: page copy (for Frontend)

Source of truth for the text on the public "How it works" page (#240). Every claim matches release/1.0 and the README demo section. Don't add numbers (speed, accuracy, user counts): none have been measured for public claims.

## Header link
**How it works**

## Home hero link
See how it works →

## Page title / meta
- `<title>`: How DealFlow works: sell and buy with AI
- meta description: DealFlow's AI agents help you price and publish a used item, or find the best deals within your budget, in one conversation.

## Hero
**H1:** Sell and buy with AI, in one conversation
**Sub:** Tell DealFlow what you have or what you want, in English or Hinglish. Our AI agents research real market prices, ask only what matters, and do the busywork. You stay in control of every step.

## Video section
**H2:** Watch the 2-minute demo
**Caption:** Recorded on a test build with live AI and web search. The listings and photos in the demo are test data.
(Video: `/demo/dealflow-demo.mp4`, lazy-loaded, `preload="none"`, poster image; add an accessible label "DealFlow demo video".)

## Diagram section
**H2:** One supervisor, specialised agents
**Intro:** A supervisor routes each message to the right agent. Every agent does one job and hands off to the next.

Diagram labels (Architect to confirm against the code):
- **Supervisor**
- **Seller agent:** Understand → Clarify → Market lookup → Web research → Price → Write ad → Publish
- **Buyer deal agent:** Budget & needs → Search listings → Market price → Rank deals → Refine

**Footnote:** Prices come from our market database first. If there isn't enough recent data, the agent searches the web live and shows its sources. Nothing is published until you click Publish.

## Cards
### 1. Sell with AI
**Image:** `seller-price-with-sources.png` (alt: "AI price proposal with reasons and source links")
**Text:** Describe your item in your own words. The agent asks a few key questions, checks real market prices, and suggests a price with reasons and clickable sources. It then writes the ad for you, and you publish when you're ready.
**CTA:** Sell with AI → (opens the assistant in "Help me sell (AI)" mode)

### 2. Buy with AI
**Image:** `buyer-deals.png` (alt: "Ranked deal cards within the buyer's budget")
**Text:** Tell us your budget and what you need. The deal agent finds listings on DealFlow, compares them with market prices, ranks the best deals and explains each pick. Refine with one tap, for example "Cheaper" or "Only Mumbai".
**CTA:** Find deals → (opens the buyer deal agent)

### 3. Help / ask anything
**Image:** none in Docs/demo yet. Use `seller-published.png` (alt: "Ad published from the conversation") or an icon; don't fake a chat screenshot.
**Text:** Not sure where to start? Open the assistant and ask anything about buying, selling or using DealFlow.
**CTA:** Open assistant → (opens the assistant panel)

## Footer note
Demo listings shown on this page are test data. AI suggestions can be wrong: always check the price and details before you publish or buy.
