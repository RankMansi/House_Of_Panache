import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import { issueNumber, longDate } from "../lib/format";
import { RackBand, Storefront } from "./art";
import Eras from "./Eras";
import StudioSpecimen from "./StudioSpecimen";

const NAV = [
  ["Front page", "#front"],
  ["The closet", "#the-closet"],
  ["The hunt", "#the-hunt"],
  ["The fitting", "#the-fitting"],
  ["The fine print", "#the-fine-print"],
];

const FORECAST = [
  ["Denim", "40% chance", "light wash, low rise"],
  ["Leather", "light showers", "bombers, mostly"],
  ["Y2K", "heatwave", "baby tees everywhere"],
  ["Tweed", "clear skies", "blazers return"],
  ["Linen", "gentle breeze", "wrinkles welcome"],
];

const STEPS = [
  {
    id: "the-closet",
    n: "I",
    title: "Bring your closet.",
    body: "Photograph up to ten pieces you already own, one garment per photo. The stylist reads each one and tags its category, type, colour and style. Got a tag wrong? Fix it by hand.",
    icon: "M14 30 l10 -6 v-6 a6 6 0 1 1 6 -6 M24 24 l-16 10 h48 l-16 -10",
  },
  {
    id: "the-hunt",
    n: "II",
    title: "Name the occasion.",
    body: "Brunch, a gig, an interview. Tell it your budget for the whole outfit and your size. Send a moodboard screenshot if words won't do.",
    icon: "M10 44 h44 M14 44 v-24 h36 v24 M20 20 v-8 h24 v8 M26 30 h12",
  },
  {
    id: "the-hunt-2",
    n: "III",
    title: "We hunt secondhand.",
    body: "It searches a live Shopify catalog for secondhand pieces, keeps only listings with a real store link, skips known size mismatches and stays inside your budget.",
    icon: "M26 26 m-14 0 a14 14 0 1 0 28 0 a14 14 0 1 0 -28 0 M36 36 l14 14",
  },
  {
    id: "the-fitting",
    n: "IV",
    title: "Get dressed.",
    body: "Outfits mix what you own, which is free, with finds to buy, each with a printed receipt. Say ♥ or ✗ and it learns what you like.",
    icon: "M16 14 h32 v40 h-32z M22 24 h20 M22 32 h20 M22 40 h12",
  },
];

const MAKERS = ["Esha Gohil", "Farah Song", "Hailey Gamer", "Mansi Rank"];

const BUBBLES = [
  { who: "you", text: "something y2k for brunch, under $50 · size S" },
  { who: "ticker", text: "Searching for secondhand pieces…" },
  { who: "stylist", text: "Paired your low-rise jeans with a $24.49 baby tee from Ragstock. Change from your fifty: $25.51." },
];

function StudioStamp({ className = "" }: { className?: string }) {
  const navigate = useNavigate();
  return (
    <button type="button" onClick={() => navigate("/studio")} className={`stamp stamp-solid text-xs ${className}`}>
      Enter the Studio
    </button>
  );
}

function InkHeart() {
  return (
    <motion.svg
      viewBox="0 0 24 22"
      className="mx-0.5 inline-block h-[0.85em] w-[0.85em] align-[-0.12em] text-oxblood"
      aria-hidden
    >
      <motion.path
        d="M12 20C12 20 3 13.6 3 8.2A4.2 4.2 0 0 1 12 7a4.2 4.2 0 0 1 9 1.2C21 13.6 12 20 12 20Z"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.4"
        initial={{ pathLength: 0 }}
        whileInView={{ pathLength: 1 }}
        viewport={{ once: true }}
        transition={{ duration: 0.85, ease: "easeInOut", delay: 0.2 }}
      />
      <motion.path
        d="M12 20C12 20 3 13.6 3 8.2A4.2 4.2 0 0 1 12 7a4.2 4.2 0 0 1 9 1.2C21 13.6 12 20 12 20Z"
        fill="currentColor"
        initial={{ opacity: 0 }}
        whileInView={{ opacity: 1 }}
        viewport={{ once: true }}
        transition={{ duration: 0.35, delay: 0.85 }}
      />
    </motion.svg>
  );
}

const RING = "M110 110 m-84 0 a84 84 0 1 1 168 0 a84 84 0 1 1 -168 0";

function MakersSeal() {
  return (
    <motion.div
      className="relative h-44 w-44 shrink-0 text-ink sm:h-52 sm:w-52"
      initial={{ scale: 1.35, opacity: 0, rotate: -14 }}
      whileInView={{ scale: 1, opacity: 1, rotate: 0 }}
      viewport={{ once: true, margin: "-20px" }}
      transition={{ type: "spring", stiffness: 380, damping: 18 }}
    >
      <ul className="sr-only">
        {MAKERS.map((name) => (
          <li key={name}>{name}</li>
        ))}
      </ul>
      <div className="absolute inset-0 animate-[spin_70s_linear_infinite] hover:[animation-play-state:paused]">
        <svg viewBox="0 0 220 220" className="h-full w-full" aria-hidden>
          <defs>
            <path id="makers-ring" d={RING} />
          </defs>
          <text fontFamily="Oswald, sans-serif" fontSize="13" fontWeight="500" letterSpacing="2.4" fill="currentColor">
            <textPath href="#makers-ring" textLength={2 * Math.PI * 84 - 4} lengthAdjust="spacing">
              {MAKERS.map((name) => (
                <tspan key={name}>
                  {name.toUpperCase()}
                  <tspan fill="#8b2420"> ♥ </tspan>
                </tspan>
              ))}
            </textPath>
          </text>
        </svg>
      </div>
      <svg viewBox="0 0 220 220" className="pointer-events-none absolute inset-0 h-full w-full" fill="none" aria-hidden>
        <circle cx="110" cy="110" r="104" stroke="#1b1712" strokeWidth="1.2" />
        <circle cx="110" cy="110" r="68" stroke="#8b2420" strokeWidth="1.6" />
        <circle cx="110" cy="110" r="63" stroke="#8b2420" strokeWidth="0.8" />
        <text x="110" y="92" textAnchor="middle" fontFamily="Oswald, sans-serif" fontSize="8" letterSpacing="2.5" fill="#8b2420">
          MADE BY
        </text>
        <text x="110" y="126" textAnchor="middle" fontFamily="Playfair Display, serif" fontSize="38" fontWeight="900" fill="#8b2420">
          AD
        </text>
        <text x="110" y="143" textAnchor="middle" fontFamily="Oswald, sans-serif" fontSize="7" letterSpacing="2" fill="#8b2420">
          EST · 2026
        </text>
      </svg>
    </motion.div>
  );
}

function PageCorner() {
  const navigate = useNavigate();
  return (
    <motion.button
      type="button"
      onClick={() => navigate("/studio")}
      className="group fixed bottom-0 right-0 z-40 h-28 w-28 sm:h-36 sm:w-36"
      aria-label="Turn the page and step inside the Studio"
      initial="rest"
      whileHover="hover"
      animate="rest"
    >
      <motion.div
        variants={{ rest: { width: 64, height: 64 }, hover: { width: 104, height: 104 } }}
        transition={{ type: "spring", stiffness: 260, damping: 20 }}
        className="absolute bottom-0 right-0"
        style={{
          background: "linear-gradient(135deg, #15110d 0 50%, #e6d9bf 50% 56%, #fbf8f1 70%, #d8c7a4 100%)",
          boxShadow: "-6px -6px 14px -4px #0006",
        }}
      />
      <span className="pointer-events-none absolute bottom-[72px] right-4 w-40 rotate-[-6deg] text-right font-serif text-sm italic text-oxblood sm:bottom-[92px]">
        turn the page,
        <br />
        step inside →
      </span>
    </motion.button>
  );
}

export default function Landing() {
  return (
    <div className="min-h-[100dvh]">
      <main className="sheet flex min-h-[100dvh] w-full flex-col">
        <div id="front" className="flex min-h-[100dvh] flex-col">
        {/* masthead */}
        <header className="shrink-0 px-4 pt-4 sm:px-8 sm:pt-6 lg:px-12">
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className="font-display text-2xl font-black leading-none">Nº{issueNumber()}</p>
              <p className="label mt-1 text-[0.6rem]">{longDate()}</p>
              <span className="mt-1 block h-0.5 w-8 bg-oxblood" />
            </div>
            <div className="hidden flex-col items-center sm:flex">
              <div className="flex items-center gap-3 font-mono text-xs">
                <span>EST</span>
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-oxblood font-display text-lg font-bold text-paper ring-2 ring-oxblood ring-offset-2 ring-offset-paper">
                  P
                </span>
                <span>2026</span>
              </div>
            </div>
            <p className="label max-w-[46%] text-right text-[0.52rem] leading-relaxed sm:max-w-[230px] sm:text-[0.58rem]">
              The daily paper of a very small secondhand atelier · New York
              <span className="mt-1 ml-auto block h-0.5 w-8 bg-oxblood" />
            </p>
          </div>

          <h1 className="mt-3 text-center font-display text-[clamp(2.6rem,9.2vw,6.75rem)] font-black leading-[0.9] tracking-tight sm:mt-4">
            <span className="font-normal italic">The</span> Panache Gazette
          </h1>
          <div className="rule-double mt-4" />

          <nav className="mt-3 flex flex-wrap items-center justify-between gap-3 pb-3">
            <ul className="flex flex-wrap gap-x-5 gap-y-1">
              {NAV.map(([label, href], i) => (
                <li key={href}>
                  <a href={href} className={`label text-[0.66rem] hover:text-oxblood ${i === 0 ? "text-oxblood" : ""}`}>
                    {label}
                  </a>
                </li>
              ))}
            </ul>
            <div className="flex items-center gap-4">
              <span className="hidden font-serif text-sm italic text-ink-soft md:inline">No login · No checkout · Real shops</span>
              <StudioStamp />
            </div>
          </nav>
          <div className="h-px bg-ink" />
        </header>

        {/* front page fills the rest of the first screen; columns stack until the desktop width */}
        <section className="grid min-h-0 flex-1 content-start gap-0 px-4 sm:px-8 md:grid-cols-2 lg:px-12 xl:grid-cols-[minmax(16rem,1fr)_minmax(20rem,1.45fr)_minmax(16rem,1fr)]">
          <article className="order-2 border-ink py-5 md:border-r md:pr-6 xl:order-1 xl:border-r xl:py-6 xl:pr-8">
            <p className="label text-oxblood">Style desk</p>
            <h2 className="mt-2 font-display text-2xl font-bold leading-tight">Your closet already has half the outfit.</h2>
            <p className="label mt-1 text-[0.58rem] text-ink-soft">by our wardrobe correspondent</p>
            <p className="mt-3 font-serif text-[1.02rem] leading-relaxed first-letter:float-left first-letter:mr-2 first-letter:font-display first-letter:text-6xl first-letter:font-black first-letter:leading-[0.8] first-letter:text-oxblood">
              Every morning the same jeans get passed over for something you don't own yet. House of Panache starts from the other end. It looks at what's already hanging in your closet and finds only the missing piece, secondhand, from a real shop.
            </p>
            <p className="mt-3 font-serif text-[1.02rem] italic leading-relaxed text-ink-soft">"You don't need a new wardrobe. You need the one thing that makes the old one work."</p>
            <div className="mt-5 border-2 border-double border-ink p-3">
              <p className="label text-center">Opening hours</p>
              <ul className="mt-2 space-y-1 font-mono text-xs">
                <li className="flex">
                  <span>Always</span>
                  <span className="dotted-leader" />
                  <span>open</span>
                </li>
                <li className="flex">
                  <span>Login</span>
                  <span className="dotted-leader" />
                  <span>none</span>
                </li>
                <li className="flex">
                  <span>Closet</span>
                  <span className="dotted-leader" />
                  <span>10 pieces</span>
                </li>
              </ul>
            </div>
          </article>

          <article className="order-1 flex flex-col border-ink py-5 md:col-span-2 md:border-b xl:order-2 xl:col-span-1 xl:border-b-0 xl:border-r xl:px-8 xl:py-6">
            <p className="label text-oxblood">On the front page</p>
            <h2 className="mt-2 font-display text-[clamp(2.4rem,5vw,3.75rem)] font-black leading-[0.95]">Re-dressed, not re-bought.</h2>
            <p className="mt-2 font-display text-xl italic">Your wardrobe, re-styled with secondhand finds.</p>
            <p className="mt-3 max-w-lg font-serif text-[1.02rem] leading-relaxed text-ink-soft">
              Tell the stylist where you're going and what you'll spend. It pairs the pieces you own with secondhand listings that fit your style, your size and your budget, then hands you the receipt.
            </p>
            <Storefront className="mx-auto mt-4 h-[clamp(150px,26vh,280px)] w-full max-w-xl" />
            <a href="#the-closet" className="label mt-2 inline-block text-[0.62rem] text-oxblood hover:underline">
              Continued on page 2 →
            </a>
          </article>

          <article className="order-3 py-5 md:pl-6 xl:py-6 xl:pl-8">
            <p className="label text-oxblood">Today's forecast</p>
            <h2 className="mt-2 font-display text-2xl font-bold leading-tight">Trends, chalked at noon</h2>
            <ul className="mt-4 space-y-3">
              {FORECAST.map(([what, odds, note]) => (
                <li key={what}>
                  <div className="flex font-display text-lg font-bold">
                    <span>{what}</span>
                    <span className="dotted-leader" />
                    <span className="font-mono text-sm font-normal text-oxblood">{odds}</span>
                  </div>
                  <p className="font-serif text-sm italic text-ink-soft">{note}</p>
                </li>
              ))}
            </ul>
            <div className="mt-6 flex items-center gap-3">
              <svg viewBox="0 0 40 40" className="h-10 w-10 shrink-0" fill="none" stroke="#1b1712" strokeWidth="1.5" aria-hidden>
                <circle cx="20" cy="20" r="7" />
                {Array.from({ length: 8 }, (_, i) => (
                  <path key={i} d="M20 4 v6" transform={`rotate(${i * 45} 20 20)`} />
                ))}
              </svg>
              <p className="font-serif text-sm italic">Good weather for a thrift run.</p>
            </div>
            <div className="mt-6 border border-ink p-3 text-center">
              <p className="label text-oxblood">Avviso</p>
              <p className="mt-1 font-display text-lg font-bold leading-snug">We never buy for you.</p>
              <p className="font-serif text-sm italic text-ink-soft">Every find links to the real shop.</p>
            </div>
          </article>
        </section>
        </div>

        {/* how it works */}
        <section className="border-t-2 border-ink px-4 py-12 sm:px-8 lg:px-12">
          <div className="flex items-center gap-4">
            <span className="h-px flex-1 bg-ink" />
            <h2 className="font-deco text-3xl sm:text-5xl">How it Works</h2>
            <span className="h-px flex-1 bg-ink" />
          </div>
          <p className="mt-2 text-center font-serif italic text-ink-soft">Four columns, one stylist, zero checkout.</p>
          <div className="mt-8 grid gap-8 sm:grid-cols-2 lg:grid-cols-4 lg:gap-0">
            {STEPS.map((s, i) => (
              <motion.article
                id={s.id}
                key={s.id}
                initial={{ opacity: 0, y: 16 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, margin: "-60px" }}
                transition={{ delay: i * 0.1 }}
                className={`scroll-mt-6 ${i > 0 ? "lg:border-l lg:border-ink" : ""} lg:px-6`}
              >
                <div className="flex items-baseline justify-between">
                  <span className="font-display text-5xl font-black text-oxblood">{s.n}</span>
                  <svg viewBox="0 0 64 64" className="h-12 w-12" fill="none" stroke="#1b1712" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                    <path d={s.icon} />
                  </svg>
                </div>
                <h3 className="mt-3 font-display text-2xl font-bold">{s.title}</h3>
                <p className="mt-2 font-serif leading-relaxed text-ink-soft">{s.body}</p>
              </motion.article>
            ))}
          </div>
        </section>

        <div className="mx-4 h-px bg-ink sm:mx-8 lg:mx-12" />
        <Eras />

        {/* specimen */}
        <section className="border-t-2 border-ink">
          <div className="px-4 pt-12 text-center sm:px-8 lg:px-12">
            <p className="label text-oxblood">Exhibit A</p>
            <h2 className="mt-2 font-display text-4xl font-black sm:text-5xl">A morning in the fitting room</h2>
            <p className="mx-auto mt-2 max-w-xl font-serif italic text-ink-soft">
              The same Studio answer, opened on the table: what you already own, the one piece worth buying, and the slip that proves the price.
            </p>
          </div>
          <div className="relative mt-8 h-[300px] overflow-hidden sm:h-[340px]">
            <RackBand className="absolute inset-0 h-full w-full" />
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 px-4">
              {BUBBLES.map((b, i) => (
                <motion.div
                  key={i}
                  initial={{ opacity: 0, y: 14 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true }}
                  transition={{ delay: 0.3 + i * 0.9 }}
                  className={
                    b.who === "you"
                      ? "max-w-sm self-center bg-ink px-4 py-2.5 font-mono text-sm text-paper shadow-lg sm:translate-x-16"
                      : b.who === "ticker"
                        ? "cursor-blink bg-paper/90 px-3 py-1.5 font-mono text-xs shadow"
                        : "max-w-sm bg-receipt px-4 py-3 font-serif text-[1.02rem] shadow-xl sm:-translate-x-16"
                  }
                >
                  {b.who === "stylist" && <span className="label mb-1 block text-[0.58rem] text-oxblood">The stylist</span>}
                  {b.text}
                </motion.div>
              ))}
            </div>
          </div>
          <div className="bg-paper-deep/60 px-4 py-10 sm:px-8 lg:px-12">
            <div className="mx-auto max-w-6xl">
              <StudioSpecimen />
            </div>
          </div>
        </section>

        {/* fine print */}
        <section id="the-fine-print" className="scroll-mt-6 border-t-2 border-ink px-4 py-12 sm:px-8 lg:px-12">
          <div className="grid gap-8 lg:grid-cols-[1fr_2fr]">
            <div>
              <p className="label text-oxblood">The fine print</p>
              <h2 className="mt-2 font-display text-4xl font-black leading-tight">Promises, set in small type.</h2>
              <StudioStamp className="mt-6" />
            </div>
            <ul className="grid gap-px bg-ink sm:grid-cols-2">
              {[
                ["We never buy anything.", "We only link out to the store. Checkout is between you and the shop."],
                ["Prices are copied, never typed.", "Every price and link on a card comes straight from the catalog, not from the AI."],
                ["Style, fit and price. Never your body.", "The stylist talks about clothes, not the person in them."],
                ["One click to forget you.", "Burn the file in the Studio and every photo, preference and note is deleted."],
                ["Secondhand first.", "Searches favour pre-loved listings with real merchant links."],
                ["Your budget is the whole look.", "One number covers everything you'd buy for an outfit. Your own pieces are free."],
              ].map(([t, b]) => (
                <li key={t} className="bg-paper p-5">
                  <p className="font-display text-lg font-bold">{t}</p>
                  <p className="mt-1 font-serif text-ink-soft">{b}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* classifieds footer */}
        <footer className="border-t-[3px] border-double border-ink px-4 pb-36 pt-8 sm:px-8 lg:px-12">
          <p className="label text-center">Classifieds</p>
          <div className="mt-4 grid gap-4 font-mono text-xs sm:grid-cols-4">
            {[
              "WANTED: one good jacket. Must go with everything. Apply within.",
              "FOUND: jeans that fit. Owner too surprised to claim them.",
              "FOR TRADE: three identical black tees for one interesting shirt.",
              "LOST: the will to buy new. Reward: a better closet.",
            ].map((ad) => (
              <p key={ad} className="border border-ink p-3 leading-relaxed">
                {ad}
              </p>
            ))}
          </div>
          <div className="mt-12 border-t-[3px] border-double border-ink pt-10">
            <div className="grid gap-10 lg:grid-cols-[1fr_auto] lg:items-center">
              <div className="max-w-md">
                <p className="label text-oxblood">Colophon</p>
                <p className="mt-3 font-serif text-xl italic leading-snug text-ink-soft">
                  The daily paper of a very small secondhand atelier. We link out. We never buy.
                </p>
                <ul className="mt-5 space-y-1.5 whitespace-nowrap font-mono text-[0.72rem] text-ink-soft">
                  <li className="flex">
                    <span>Set in</span>
                    <span className="dotted-leader" />
                    <span>Playfair, Garamond &amp; Courier</span>
                  </li>
                  <li className="flex">
                    <span>Printed on</span>
                    <span className="dotted-leader" />
                    <span>secondhand pixels</span>
                  </li>
                  <li className="flex">
                    <span>Filed for</span>
                    <span className="dotted-leader" />
                    <span>COMS 4995</span>
                  </li>
                </ul>
              </div>

              <div className="flex flex-col items-center gap-6 sm:flex-row sm:justify-end sm:pr-24 lg:pr-32">
                <div className="text-center sm:text-right">
                  <p className="font-display text-[2.1rem] font-black leading-none tracking-tight sm:text-[2.5rem]">House of Panache</p>
                  <motion.span
                    className="mx-auto mt-3 block h-px bg-oxblood sm:mr-0"
                    initial={{ width: 0 }}
                    whileInView={{ width: "100%" }}
                    viewport={{ once: true }}
                    transition={{ duration: 0.7, ease: "easeOut", delay: 0.15 }}
                    aria-hidden
                  />
                  <p className="mt-3 font-serif text-lg italic leading-snug text-ink-soft">
                    made with <InkHeart />
                    <span className="sr-only">love </span>
                    by <span className="font-display text-[1.1rem] font-bold not-italic text-ink">Agentic Divas</span>
                  </p>                </div>
                <MakersSeal />
              </div>
            </div>

            <div className="mt-10 flex flex-wrap items-center justify-center gap-x-4 gap-y-1 border-t border-ink pt-3 font-mono text-[0.66rem] text-ink-soft sm:justify-between sm:pr-24 lg:pr-32">
              <span>Nº{issueNumber()} · {longDate()}</span>
              <span className="italic">All the news that fits.</span>
            </div>
          </div>
        </footer>
      </main>
      <PageCorner />
    </div>
  );
}
