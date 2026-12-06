import { motion } from "framer-motion";
import { useId } from "react";
import type { Outfit } from "../lib/api";
import { money } from "../lib/format";

function Barcode({ seed }: { seed: string }) {
  let h = 0;
  for (const ch of seed) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  const bars: number[] = [];
  for (let i = 0; i < 46; i++) {
    h = (h * 1103515245 + 12345) >>> 0;
    bars.push(1 + (h % 3));
  }
  let x = 0;
  return (
    <svg viewBox="0 0 150 34" className="h-8 w-full" preserveAspectRatio="none" aria-hidden>
      {bars.map((w, i) => {
        const rect = i % 2 === 0 ? <rect key={i} x={x} y={0} width={w} height={34} fill="#1b1712" /> : null;
        x += w + (i % 2 ? 1 : 0);
        return rect;
      })}
    </svg>
  );
}

export function BudgetGlass({ total, budget }: { total: number; budget: number | null }) {
  const clipId = useId();
  if (!budget) return null;
  const fill = Math.min(1, total / budget);
  return (
    <div className="flex flex-col items-center gap-1" title={`${money(total)} of ${money(budget)}`}>
      <svg viewBox="0 0 40 64" className="h-20 w-12" aria-hidden>
        <defs>
          <clipPath id={clipId}>
            <path d="M6 4 L34 4 L30 60 L10 60 Z" />
          </clipPath>
        </defs>
        <g clipPath={`url(#${clipId})`}>
          <rect x="0" y="0" width="40" height="64" fill="#fbf8f1" />
          <motion.rect
            x="0"
            width="40"
            fill="#c8963e"
            initial={{ y: 64, height: 0 }}
            animate={{ y: 60 - fill * 56, height: fill * 56 + 4 }}
            transition={{ duration: 1.1, ease: "easeOut", delay: 0.5 }}
          />
          <motion.rect
            x="0"
            width="40"
            height="4"
            fill="#f6ecd2"
            initial={{ y: 64 }}
            animate={{ y: 58 - fill * 56 }}
            transition={{ duration: 1.1, ease: "easeOut", delay: 0.5 }}
          />
        </g>
        <path d="M6 4 L34 4 L30 60 L10 60 Z" fill="none" stroke="#1b1712" strokeWidth="1.6" />
      </svg>
      <span className="label text-[0.55rem] text-ink-soft">{Math.round(fill * 100)}% of budget</span>
    </div>
  );
}

export default function Receipt({ outfit, number }: { outfit: Outfit; number: number }) {
  const change = outfit.budget_max != null ? outfit.budget_max - outfit.total_price : null;
  return (
    <motion.div
      initial={{ clipPath: "inset(0 0 100% 0)" }}
      animate={{ clipPath: "inset(0 0 -10% 0)" }}
      transition={{ duration: 0.9, ease: [0.3, 0.6, 0.3, 1], delay: 0.25 }}
      className="w-full max-w-[250px]"
    >
      <div className="receipt-edge my-2 px-4 py-4 font-mono text-[0.72rem] leading-relaxed text-ink shadow-[0_10px_18px_-10px_#0007]">
        <div className="text-center">
          <p className="font-bold tracking-[0.2em]">HOUSE OF PANACHE</p>
          <p className="text-[0.62rem]">SECONDHAND ATELIER · NO. {String(number).padStart(4, "0")}</p>
        </div>
        <div className="my-2 border-t border-dashed border-ink" />
        <p className="font-bold uppercase">{outfit.title}</p>
        <ul className="mt-1 space-y-1">
          {outfit.listings.map((l) => (
            <li key={l.id} className="flex items-baseline">
              <span className="line-clamp-1 max-w-[140px]">{l.title}</span>
              <span className="mx-1 flex-1 border-b border-dotted border-ink-soft" />
              <span>{money(l.price)}</span>
            </li>
          ))}
          {outfit.closet_items.map((c) => (
            <li key={c.item_id} className="flex items-baseline text-ink-soft">
              <span className="line-clamp-1 max-w-[140px]">({[c.color, c.type].filter(Boolean).join(" ") || "your closet"})</span>
              <span className="mx-1 flex-1 border-b border-dotted border-ink-soft" />
              <span>$0.00</span>
            </li>
          ))}
        </ul>
        <div className="my-2 border-t border-dashed border-ink" />
        <p className="flex justify-between text-sm font-bold">
          <span>TOTAL</span>
          <span>{money(outfit.total_price)}</span>
        </p>
        {outfit.budget_max != null && (
          <>
            <p className="flex justify-between">
              <span>BUDGET</span>
              <span>{money(outfit.budget_max)}</span>
            </p>
            <p className="flex justify-between">
              <span>CHANGE</span>
              <span>{money(change)}</span>
            </p>
          </>
        )}
        <div className="mt-3">
          <Barcode seed={outfit.title + outfit.total_price} />
        </div>
        <p className="mt-1 text-center text-[0.6rem] tracking-[0.18em]">THANK YOU · KEEP THIS SLIP</p>
      </div>
    </motion.div>
  );
}
