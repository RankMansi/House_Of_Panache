import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import { issueNumber, longDate } from "../lib/format";
import { RackBand, SPECIMEN_ART, Storefront } from "./art";
import StudioSpecimen from "./StudioSpecimen";

const HOW = [
  ["Press Enter the Studio.", "No login. It opens your own studio with three panels."],
  ["Fill your closet, on the left.", "Upload photos of clothes you already own, one garment per photo."],
  ["Search, in the middle.", "Type the occasion and your budget, for example: y2k top for brunch, under $50."],
  ["Get your outfits.", "Each one mixes your own pieces with secondhand finds, with prices and real shop links. Press ♥ or ✗ and it learns your taste."],
];

const FORECAST = [
  ["Your closet", "upload", "up to ten photos, tagged for you", "M14 30 l10 -6 v-6 a6 6 0 1 1 6 -6 M24 24 l-16 10 h48 l-16 -10"],
  ["Your style", "learned", "a profile built from your closet and chats", "M12 16 h40 v32 h-40z M20 28 a5 5 0 1 0 10 0 a5 5 0 1 0 -10 0 M36 26 h10 M36 34 h10 M18 42 h14"],
  ["Secondhand search", "live", "real listings with real shop links", "M26 26 m-14 0 a14 14 0 1 0 28 0 a14 14 0 1 0 -28 0 M36 36 l14 14"],
  ["Full outfits", "in budget", "one total for the whole look", "M16 12 h32 v42 l-5 -4 l-5 4 l-6 -4 l-6 4 l-5 -4 l-5 4z M22 22 h20 M22 30 h20 M22 38 h12"],
  ["Feedback", "♥ or ✗", "it remembers what you like", "M32 50 C10 34 14 16 26 16 c4 0 6 3 6 6 c0 -3 2 -6 6 -6 c12 0 16 18 -6 34z"],
  ["Agent progress", "live", "watch every step it takes while it works", "M12 20 l4 4 l8 -8 M30 20 h22 M12 34 l4 4 l8 -8 M30 34 h22 M12 48 l4 4 l8 -8 M30 48 h22"],
];

const MAKERS = ["Esha Gohil", "Farah Song", "Hailey Gamer", "Mansi Rank"];

function StudioStamp({ className = "", big = false }: { className?: string; big?: boolean }) {
  const navigate = useNavigate();
  return (
    <button
      type="button"
      onClick={() => navigate("/studio")}
      className={`stamp stamp-solid ${big ? "" : "text-xs"} ${className}`}
      style={big ? { fontSize: "1.2rem", padding: "1rem 2.2rem" } : undefined}
    >
      Enter the Studio{big ? " →" : ""}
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
          <p className="mx-auto mt-3 max-w-3xl text-center font-serif text-[1.2rem] leading-snug">
            A digital closet that saves your clothes, finds secondhand pieces in your style, and builds outfits for you automatically.
          </p>
          <div className="mt-4 flex flex-col items-center gap-2">
            <StudioStamp big />
            <span className="font-serif text-sm italic text-ink-soft">Start here · No login · No checkout · Real shops</span>
          </div>
          <div className="rule-double mt-4" />

          <div className="h-px bg-ink" />
        </header>

        {/* front page fills the rest of the first screen; columns stack until the desktop width */}
        <section className="flex-1 px-4 sm:px-8 lg:px-12">
          {/* row one: how to use it first, as four steps across the page */}
          <div className="border-b-2 border-ink py-6">
            <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
              <div>
                <h2 className="font-display text-[clamp(2rem,3.2vw,2.8rem)] font-black leading-[0.95]">How to use it</h2>
                <span className="mt-2 block h-1.5 w-14 bg-oxblood" aria-hidden />
                <p className="mt-3 font-display text-lg italic leading-snug">Four steps. We never buy for you: every find links to the real shop.</p>
              </div>
              <Storefront className="hidden h-28 w-56 shrink-0 lg:block" />
              <div className="flex flex-col items-start gap-1 sm:items-end">
                <StudioStamp big />
                <span className="font-serif text-sm italic text-ink-soft">Got it? Press the button to start.</span>
              </div>
            </div>
            <ol className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {HOW.map(([title, body], i) => (
                <li key={title} className="border border-ink bg-receipt/70 p-4">
                  <div className="flex items-center gap-3">
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-oxblood font-display text-xl font-bold text-paper">{i + 1}</span>
                    <p className="font-display text-xl font-bold leading-tight">{title}</p>
                  </div>
                  <p className="mt-2 font-serif text-[0.95rem] leading-snug text-ink-soft">{body}</p>
                </li>
              ))}
            </ol>
          </div>

          {/* row two: what it is, why, what you can do */}
          <div className="grid md:grid-cols-3">
            <article className="flex flex-col border-ink py-6 md:border-r md:pr-7">
              <h2 className="font-display text-[clamp(2rem,3.2vw,2.8rem)] font-black leading-[0.95]">What it is</h2>
              <span className="mt-2 block h-1.5 w-14 bg-oxblood" aria-hidden />
              <p className="mt-3 font-display text-lg italic leading-snug">A closet that styles itself.</p>
              <p className="mt-2 font-serif text-[0.98rem] leading-relaxed text-ink-soft">
                House of Panache keeps your clothes in one place. It reads your closet, learns your style, searches secondhand shops for pieces that match, and puts full outfits together for you.
              </p>
              <RackBand className="mt-4 min-h-[7rem] w-full flex-1 border border-ink" />
            </article>

            <article className="flex flex-col border-ink py-6 md:border-r md:px-7">
              <h2 className="font-display text-[clamp(2rem,3.2vw,2.8rem)] font-black leading-[0.95]">Why</h2>
              <span className="mt-2 block h-1.5 w-14 bg-oxblood" aria-hidden />
              <p className="mt-3 font-display text-lg italic leading-snug">Re-dressed, not re-bought.</p>
              <p className="mt-2 font-serif text-[0.98rem] leading-relaxed text-ink-soft">
                Most of the outfit is already in your closet. You only buy the missing piece, secondhand, inside your budget.
              </p>
              <div className="mt-4 flex flex-1 items-end gap-3">
                {[
                  [SPECIMEN_ART.jeans, "yours · free"],
                  [SPECIMEN_ART.sneakers, "yours · free"],
                  [SPECIMEN_ART.babyTee, "buy · $24.49"],
                ].map(([src, cap], i) => (
                  <figure key={i} className="flex-1 bg-receipt p-1.5 shadow">
                    <img src={src} alt="" className="aspect-[4/5] w-full object-cover" />
                    <figcaption className={`mt-1 text-center font-mono text-[0.68rem] ${i === 2 ? "font-bold text-oxblood" : ""}`}>{cap}</figcaption>
                  </figure>
                ))}
              </div>
            </article>

            <article className="flex flex-col py-6 md:pl-7">
              <h2 className="font-display text-[clamp(2rem,3.2vw,2.8rem)] font-black leading-[0.95]">What you can do</h2>
              <span className="mt-2 block h-1.5 w-14 bg-oxblood" aria-hidden />
              <p className="mt-3 font-display text-lg italic leading-snug">Inside the Studio.</p>
              <ul className="mt-3 flex flex-1 flex-col justify-between gap-2">
                {FORECAST.map(([what, odds, note, icon]) => (
                  <li key={what} className="flex items-start gap-3">
                    <svg viewBox="0 0 64 64" className="mt-0.5 h-8 w-8 shrink-0" fill="none" stroke="#8b2420" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                      <path d={icon} />
                    </svg>
                    <div className="min-w-0 flex-1">
                      <div className="flex font-display text-[1.05rem] font-bold leading-tight">
                        <span>{what}</span>
                        <span className="dotted-leader" />
                        <span className="font-mono text-sm font-normal text-oxblood">{odds}</span>
                      </div>
                      <p className="font-serif text-sm italic leading-snug text-ink-soft">{note}</p>
                    </div>
                  </li>
                ))}
              </ul>
            </article>
          </div>
        </section>
        </div>

        <div className="mx-4 h-px bg-ink sm:mx-8 lg:mx-12" />
        {/* specimen */}
        <section className="border-t-2 border-ink">
          <div className="px-4 pt-12 text-center sm:px-8 lg:px-12">
            <h2 className="font-display text-4xl font-black sm:text-5xl">An example</h2>
            <span className="mx-auto mt-3 block h-1.5 w-14 bg-oxblood" aria-hidden />
            <p className="mx-auto mt-3 max-w-2xl font-serif text-[1.05rem] text-ink-soft">
              You ask for a Y2K brunch look, size S, under $50. Two pieces come from your own closet, so they are free. The stylist buys only one piece, and the receipt shows the total.
            </p>
          </div>
          <div className="bg-paper-deep/60 px-4 py-10 sm:px-8 lg:px-12">
            <div className="mx-auto max-w-6xl">
              <StudioSpecimen />
            </div>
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
