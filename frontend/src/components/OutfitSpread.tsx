import { motion } from "framer-motion";
import { useState } from "react";
import { photoSrc, type ClosetItem, type Outfit } from "../lib/api";
import GarmentIcon from "./GarmentIcon";
import ListingCard from "./ListingCard";
import Receipt, { BudgetGlass } from "./Receipt";

export function Polaroid({ item, photo, tilt = 0 }: { item: ClosetItem; photo?: string | null; tilt?: number }) {
  const src = photoSrc(photo ?? item.photo_url);
  return (
    <figure className="group relative bg-receipt p-2 pb-3 paper-shadow" style={{ transform: `rotate(${tilt}deg)` }}>
      <div className="relative aspect-square overflow-hidden bg-paper-deep">
        {src ? (
          <img src={src} alt={item.description || item.type || "closet piece"} className="sepia-photo h-full w-full object-cover" />
        ) : (
          <GarmentIcon category={item.category} className="h-full w-full p-6 text-ink-soft" />
        )}
      </div>
      <figcaption className="mt-2 font-mono text-[0.7rem] leading-tight">
        {[item.color, item.type].filter(Boolean).join(" ") || item.description || "closet piece"}
      </figcaption>
      <span className="label absolute -right-2 -top-2 rotate-6 border-2 border-denim bg-receipt px-1.5 py-0.5 text-[0.52rem] text-denim">
        Your closet · free
      </span>
    </figure>
  );
}

type Rating = "up" | "down";

interface Props {
  outfit: Outfit;
  index: number;
  closetPhotos?: Record<string, string | null | undefined>;
  onFeedback?: (rating: Rating, note: string) => Promise<void>;
}

export default function OutfitSpread({ outfit, index, closetPhotos = {}, onFeedback }: Props) {
  const [inked, setInked] = useState<Rating | null>(null);
  const [sending, setSending] = useState(false);
  const [note, setNote] = useState("");
  const [showNote, setShowNote] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function rate(rating: Rating) {
    if (!onFeedback || sending) return;
    setSending(true);
    setError(null);
    try {
      await onFeedback(rating, note.trim());
      setInked(rating);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSending(false);
    }
  }

  return (
    <motion.section
      initial={{ opacity: 0, scaleX: 0.6 }}
      animate={{ opacity: 1, scaleX: 1 }}
      transition={{ duration: 0.6, ease: [0.2, 0.7, 0.2, 1], delay: index * 0.12 }}
      className="sheet @container relative overflow-hidden p-5 sm:p-7"
    >
      <header className="mb-4 border-b border-ink pb-3">
        <p className="label text-oxblood">
          {outfit.single ? `Option ${index + 1} · Single piece` : `Outfit ${index + 1} · Look book`}
        </p>
        <h3 className="font-display text-3xl italic leading-tight sm:text-4xl">{outfit.title}</h3>
        {outfit.why && <p className="mt-2 max-w-2xl font-serif text-[1.05rem] leading-relaxed text-ink-soft">{outfit.why}</p>}
      </header>

      <div className="grid gap-6 @2xl:grid-cols-[1fr_250px]">
        <div className="@container space-y-5">
          {outfit.closet_items.length > 0 && (
            <div>
              <p className="label mb-3 text-denim">From your closet</p>
              <div className="grid grid-cols-2 gap-4 @xl:grid-cols-3">
                {outfit.closet_items.map((item, i) => (
                  <Polaroid key={item.item_id} item={item} photo={closetPhotos[item.item_id]} tilt={i % 2 ? 1.5 : -1.5} />
                ))}
              </div>
            </div>
          )}
          {outfit.listings.length > 0 && (
            <div>
              <p className="label mb-3 text-oxblood">To buy, secondhand</p>
              <div className="grid grid-cols-2 gap-4 @xl:grid-cols-3">
                {outfit.listings.map((l) => (
                  <ListingCard key={l.id} listing={l} />
                ))}
              </div>
            </div>
          )}
        </div>

        <aside className="flex flex-row items-end justify-center gap-5 border-t border-dashed border-ink/30 pt-4 @2xl:flex-col @2xl:items-center @2xl:justify-start @2xl:gap-3 @2xl:border-0 @2xl:pt-0">
          <Receipt outfit={outfit} number={index + 1} />
          <BudgetGlass total={outfit.total_price} budget={outfit.budget_max} />
        </aside>
      </div>

      {onFeedback && (
        <footer className="mt-6 flex flex-wrap items-center gap-3 border-t border-ink/30 pt-4">
          {(["up", "down"] as Rating[]).map((r) => (
            <motion.button
              key={r}
              type="button"
              disabled={sending}
              onClick={() => rate(r)}
              animate={inked === r ? { scale: [1.18, 1], rotate: r === "up" ? -4 : 4 } : { scale: 1, rotate: 0 }}
              transition={{ type: "spring", stiffness: 500, damping: 14 }}
              className={`stamp text-xs disabled:opacity-50 ${
                inked === r
                  ? r === "up"
                    ? "bg-sage text-paper border-sage"
                    : "bg-oxblood text-paper border-oxblood"
                  : r === "up"
                    ? "text-sage hover:bg-sage/10"
                    : "text-oxblood hover:bg-oxblood/10"
              }`}
              aria-pressed={inked === r}
            >
              {r === "up" ? "♥ Keep it" : "✗ Not for me"}
            </motion.button>
          ))}
          <button type="button" className="label text-[0.62rem] underline underline-offset-4" onClick={() => setShowNote((s) => !s)}>
            {showNote ? "Hide note" : "Add a note"}
          </button>
          {showNote && (
            <input
              className="field max-w-xs flex-1"
              placeholder="too formal, love the colour…"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              maxLength={200}
            />
          )}
          {inked && <span className="font-mono text-xs text-ink-soft">Noted in your ledger.</span>}
          {error && <span className="font-mono text-xs text-oxblood">{error}</span>}
        </footer>
      )}
    </motion.section>
  );
}
