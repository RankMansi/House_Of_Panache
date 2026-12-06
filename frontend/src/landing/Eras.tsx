import { motion } from "framer-motion";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

type Mode = "colour" | "ink";

const SKIN = ["#e8c3a4", "#c58e67", "#8a5a3c", "#f0d0b4", "#a8724e"];

interface Era {
  name: string;
  caption: string;
  sub: string;
  prompt: string;
  draw: (fill: (c: string) => string, skin: string) => JSX.Element;
}

const head = (fill: (c: string) => string, skin: string) => (
  <>
    <path d="M47 40 h6 v8 h-6z" fill={fill(skin)} />
    <circle cx="50" cy="30" r="11" fill={fill(skin)} />
  </>
);

const ERAS: Era[] = [
  {
    name: "60s Mod",
    caption: "Shift & Go-Go",
    sub: "Carnaby Street",
    prompt: "Put together a 60s mod outfit for a gallery opening",
    draw: (f, s) => (
      <>
        <path d="M37 32 C35 12 65 12 63 32 L64 42 L57 42 L57 24 L43 24 L43 42 L36 42 Z" fill={f("#2b1d14")} />
        {head(f, s)}
        <path d="M30 52 l8 -4 l-3 50 h-6z M70 52 l-8 -4 l3 50 h6z" fill={f(s)} />
        <path d="M38 47 H62 L72 122 H28 Z" fill={f("#d9772b")} />
        <path d="M33 84 H67 L69 98 H31 Z" fill={f("#f7f3ea")} />
        <path d="M41 122 h6 v40 h-6z M53 122 h6 v40 h-6z" fill={f(s)} />
        <path d="M39 156 h10 v40 h-12z M51 156 h10 l2 40 h-12z" fill={f("#f7f3ea")} />
      </>
    ),
  },
  {
    name: "70s Boho",
    caption: "Flares & Fringe",
    sub: "Laurel Canyon",
    prompt: "Put together a 70s boho outfit for a weekend market",
    draw: (f, s) => (
      <>
        <path d="M36 28 C34 60 40 70 38 76 L62 76 C60 70 66 60 64 28 Z" fill={f("#6b4a2f")} />
        {head(f, s)}
        <ellipse cx="50" cy="20" rx="26" ry="5" fill={f("#b98a52")} />
        <path d="M38 20 C38 6 62 6 62 20 Z" fill={f("#b98a52")} />
        <path d="M40 47 H60 L74 58 L68 64 L62 58 L64 102 H36 L38 58 L32 64 L26 58 Z" fill={f("#efe4c8")} />
        <path d="M38 62 q12 8 24 0" strokeWidth="1" />
        <path d="M36 100 H64 L66 140 L76 200 H56 L50 140 L44 200 H24 L34 140 Z" fill={f("#4a6a8a")} />
        <path d="M24 200 h20 v4 h-20z M56 200 h20 v4 h-20z" fill={f("#6b4a2f")} />
      </>
    ),
  },
  {
    name: "80s Power",
    caption: "Shoulders First",
    sub: "Wall Street",
    prompt: "Put together an 80s power-dressing outfit for an interview",
    draw: (f, s) => (
      <>
        <path d="M30 30 C24 4 76 4 70 30 C76 44 66 50 62 44 L38 44 C34 50 24 44 30 30 Z" fill={f("#c9a24a")} />
        {head(f, s)}
        <path d="M22 50 H78 L72 60 L70 116 H30 L28 60 Z" fill={f("#8b2420")} />
        <path d="M44 50 L50 74 L56 50" fill={f("#f7f3ea")} />
        <path d="M50 74 V116" />
        <path d="M33 116 H67 L62 166 H38 Z" fill={f("#1b1712")} />
        <path d="M42 166 h6 v26 h-6z M52 166 h6 v26 h-6z" fill={f(s)} />
        <path d="M38 192 h12 v6 h-14z M50 192 h12 l2 6 h-14z" fill={f("#1b1712")} />
      </>
    ),
  },
  {
    name: "90s Grunge",
    caption: "Flannel & Boots",
    sub: "Seattle",
    prompt: "Put together a 90s grunge outfit for a gig",
    draw: (f, s) => (
      <>
        <path d="M36 30 C34 54 38 60 36 66 L64 66 C62 60 66 54 64 30 Z" fill={f("#6b4a2f")} />
        {head(f, s)}
        <path d="M38 24 C38 8 62 8 62 24 Z" fill={f("#3b3835")} />
        <path d="M37 48 H63 L76 112 L66 114 L62 80 L62 118 H38 L38 80 L34 114 L24 112 Z" fill={f("#7a2a24")} />
        <path d="M38 64 H62 M38 82 H62 M38 100 H62 M44 48 V118 M56 48 V118" strokeWidth="1" stroke="#e9c98a" opacity={f("x") === "none" ? 0 : 0.8} />
        <path d="M37 118 H63 L62 186 H52 L50 130 L48 186 H38 Z" fill={f("#4a6a8a")} />
        <path d="M40 150 h6 M54 160 h6" stroke="#f7f3ea" strokeWidth="2" opacity={f("x") === "none" ? 0 : 1} />
        <path d="M36 182 h14 v16 h-16z M50 182 h14 l2 16 h-16z" fill={f("#1b1712")} />
      </>
    ),
  },
  {
    name: "Y2K",
    caption: "Baby Tee & Low-Rise",
    sub: "Mall at Midnight",
    prompt: "Put together a Y2K outfit for brunch",
    draw: (f, s) => (
      <>
        <path d="M36 32 C34 10 66 10 64 32 L66 58 L58 58 L58 26 L42 26 L42 58 L34 58 Z" fill={f("#e8c547")} />
        {head(f, s)}
        <path d="M40 22 l-5 -4 l1 6z M60 22 l5 -4 l-1 6z" fill={f("#d94680")} />
        <path d="M38 48 H62 L68 58 L62 62 V86 H38 V62 L32 58 Z" fill={f("#e3a3b5")} />
        <path d="M40 86 H60 v8 h-20z" fill={f(s)} />
        <path d="M37 94 H63 L66 140 L74 196 H55 L50 140 L45 196 H26 L34 140 Z" fill={f("#9fbcd6")} />
        <path d="M24 196 h22 v8 h-22z M54 196 h22 v8 h-22z" fill={f("#f7f3ea")} />
      </>
    ),
  },
];

export default function Eras() {
  const [mode, setMode] = useState<Mode>("colour");
  const navigate = useNavigate();
  const fill = (c: string) => (mode === "ink" ? "none" : c);

  return (
    <section id="eras" className="px-4 py-14 sm:px-8 lg:px-12">
      <div className="mx-auto max-w-5xl text-center">
        <p className="label text-oxblood">The archive</p>
        <div className="my-3 flex items-center gap-4">
          <span className="h-px flex-1 bg-ink" />
          <h2 className="font-deco text-3xl tracking-wide sm:text-5xl">The Eras of Style</h2>
          <span className="h-px flex-1 bg-ink" />
        </div>
        <p className="mx-auto max-w-xl font-serif text-lg italic text-ink-soft">
          Pick a decade. We'll open the Studio with the request already written, so you can add a budget and send it.
        </p>

        <div className="relative mt-10 grid grid-cols-2 gap-y-10 sm:grid-cols-5">
          <div className="pointer-events-none absolute left-0 right-0 top-[212px] hidden border-t-2 border-dotted border-ink-soft sm:block" />
          {ERAS.map((era, i) => (
            <motion.button
              key={era.name}
              type="button"
              onClick={() => navigate(`/studio?prompt=${encodeURIComponent(era.prompt)}`)}
              whileHover={{ y: -8 }}
              transition={{ type: "spring", stiffness: 300, damping: 18 }}
              className="group flex flex-col items-center"
              aria-label={`Open the Studio with: ${era.prompt}`}
            >
              <svg viewBox="0 0 100 212" className="h-[212px] w-[100px]" stroke="#1b1712" strokeWidth="1.6" strokeLinejoin="round" fill="none">
                <ellipse cx="50" cy="206" rx="26" ry="4" fill="#1b171222" stroke="none" />
                {era.draw(fill, SKIN[i])}
              </svg>
              <span className="mt-4 font-mono text-sm font-bold">{era.name}</span>
              <span className="font-mono text-xs text-ink-soft">{era.caption}</span>
              <span className="font-mono text-[0.68rem] italic text-ink-soft">{era.sub}</span>
              <span className="label mt-2 text-[0.58rem] text-oxblood opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100">
                Dress me →
              </span>
            </motion.button>
          ))}
        </div>

        <div className="mt-10 inline-flex rounded-full bg-paper-deep p-1 font-mono text-xs" role="radiogroup" aria-label="Figure style">
          {(["colour", "ink"] as Mode[]).map((m) => (
            <button
              key={m}
              role="radio"
              aria-checked={mode === m}
              onClick={() => setMode(m)}
              className={`rounded-full px-4 py-1.5 uppercase tracking-widest ${mode === m ? "bg-ink text-paper" : "text-ink-soft"}`}
            >
              {m}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
