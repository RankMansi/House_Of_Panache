import { useState } from "react";
import { api, type UserRecord } from "../lib/api";
import { swatch } from "../lib/format";

export interface Prefs {
  budget: string;
  size: string;
  /** which section to shop: "" is all, like the "for women / for men" tabs on a shop site */
  shopFor: "" | "womens" | "mens";
}

export function budgetError(budget: string): string | null {
  if (!budget.trim()) return null;
  const n = Number(budget);
  if (!Number.isFinite(n) || n <= 0) return "Budget must be a number above zero.";
  return null;
}

export function Measurements({ prefs, onChange, compact = false }: { prefs: Prefs; onChange: (p: Prefs) => void; compact?: boolean }) {
  const err = budgetError(prefs.budget);
  return (
    <div className={compact ? "flex flex-wrap items-end gap-4" : "grid grid-cols-2 gap-4"}>
      <label className={compact ? "w-36" : ""}>
        <span className="label text-[0.58rem]">Budget, whole outfit</span>
        <div className="flex items-baseline">
          <span className="font-mono text-sm">$</span>
          <input
            className="field"
            inputMode="decimal"
            value={prefs.budget}
            onChange={(e) => onChange({ ...prefs, budget: e.target.value.replace(/[^0-9.]/g, "") })}
            placeholder="none"
            aria-invalid={!!err}
          />
        </div>
      </label>
      <label className={compact ? "w-28" : ""}>
        <span className="label text-[0.58rem]">Size</span>
        <input className="field" value={prefs.size} onChange={(e) => onChange({ ...prefs, size: e.target.value })} placeholder="S, M · 8" maxLength={30} />
      </label>
      <label className={compact ? "w-40" : "col-span-2"}>
        <span className="label text-[0.58rem]">Shop for</span>
        <select
          className="field cursor-pointer"
          value={prefs.shopFor}
          onChange={(e) => onChange({ ...prefs, shopFor: e.target.value as Prefs["shopFor"] })}
          aria-label="Shop for"
        >
          <option value="">All</option>
          <option value="womens">Womenswear</option>
          <option value="mens">Menswear</option>
        </select>
      </label>
      {err && <p className={`font-mono text-[0.65rem] text-oxblood ${compact ? "" : "col-span-2"}`}>{err}</p>}
    </div>
  );
}

interface Props {
  userId: string;
  name: string;
  record: UserRecord | null;
  prefs: Prefs;
  onPrefs: (p: Prefs) => void;
  onBurned: () => void;
}

export default function MyCard({ userId, name, record, prefs, onPrefs, onBurned }: Props) {
  const [confirm, setConfirm] = useState("");
  const [burning, setBurning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const profile = record?.style_profile;
  const feedback = [...(record?.feedback || [])].sort((a, b) => b.at - a.at);

  async function burn() {
    setBurning(true);
    setError(null);
    try {
      await api.deleteUser(userId);
      onBurned();
    } catch (e) {
      setError((e as Error).message);
      setBurning(false);
    }
  }

  return (
    <div className="flex h-full flex-col">
      <header className="border-b-2 border-ink pb-2">
        <p className="label text-[0.6rem] text-oxblood">Panel III · your style profile</p>
        <h2 className="font-display text-2xl font-black">My Card</h2>
      </header>

      <div className="scrollbar-thin -mx-1 flex-1 space-y-7 overflow-y-auto px-1 py-4">
        <section>
          <p className="label text-[0.6rem]">Portrait of</p>
          <p className="font-display text-2xl italic">{name}</p>
          <p className="font-mono text-[0.62rem] text-ink-soft">Card {userId}</p>
          {profile && (profile.summary || profile.tags?.length || profile.colors?.length) ? (
            <div className="mt-3 space-y-3">
              {profile.summary && <p className="font-serif text-[1.02rem] italic leading-relaxed">"{profile.summary}"</p>}
              {!!profile.tags?.length && (
                <div className="flex flex-wrap gap-1.5">
                  {profile.tags.map((t) => (
                    <span key={t} className="label border-2 border-oxblood px-2 py-0.5 text-[0.58rem] text-oxblood" style={{ transform: `rotate(${(t.length % 5) - 2}deg)` }}>
                      {t}
                    </span>
                  ))}
                </div>
              )}
              {!!profile.colors?.length && (
                <ul className="flex flex-wrap gap-3">
                  {profile.colors.map((c) => {
                    const sw = swatch(c);
                    return (
                      <li key={c} className="flex flex-col items-center gap-1">
                        <span
                          className={`h-9 w-9 rounded-full border border-ink shadow-inner ${sw ? "" : "hatched"}`}
                          style={sw ? { background: sw } : undefined}
                          title={c}
                        />
                        <span className="max-w-[60px] text-center font-mono text-[0.58rem] leading-tight">{c}</span>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          ) : (
            <p className="mt-3 font-serif italic text-ink-soft">No portrait yet. Send a moodboard or a few closet photos and the stylist will sketch one.</p>
          )}
        </section>

        <section>
          <p className="label mb-2 text-[0.6rem] text-oxblood">Measurements</p>
          <Measurements prefs={prefs} onChange={onPrefs} />
          <p className="mt-2 font-serif text-sm italic text-ink-soft">Sent with every message. These are the same boxes as under the chat. Empty a box to clear it.</p>
        </section>

        <section>
          <p className="label mb-2 text-[0.6rem] text-oxblood">The ledger · your likes and dislikes</p>
          {feedback.length ? (
            <ul className="divide-y divide-ink/20 border-y border-ink/40">
              {feedback.map((f) => (
                <li key={f.at + (f.outfit_title || "") + f.titles.join()} className="flex gap-3 py-2">
                  <span className={`mt-0.5 font-display text-lg leading-none ${f.rating === "up" ? "text-sage" : "text-oxblood"}`}>{f.rating === "up" ? "♥" : "✗"}</span>
                  <div className="min-w-0 flex-1 font-mono text-[0.68rem] leading-snug">
                    <p className="flex justify-between gap-2">
                      <span className="font-bold">{f.outfit_title || (f.rating === "up" ? "Kept" : "Passed")}</span>
                      <span className="shrink-0 text-ink-soft">{new Date(f.at * 1000).toLocaleDateString("en-US", { month: "short", day: "numeric" })}</span>
                    </p>
                    {!!f.titles.length && <p className="line-clamp-2 text-ink-soft">{f.titles.join(", ")}</p>}
                    {f.note && <p className="font-serif text-sm italic">"{f.note}"</p>}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="font-serif italic text-ink-soft">Nothing noted yet. Stamp an outfit ♥ or ✗ and it lands here.</p>
          )}
        </section>

        <section className="border-2 border-oxblood p-3">
          <p className="label text-[0.6rem] text-oxblood">Burn the file · delete my data</p>
          <p className="mt-1 font-serif text-sm">Deletes your closet, photos, preferences, portrait and ledger from the server. This can't be undone.</p>
          <label className="mt-2 block">
            <span className="font-mono text-[0.62rem]">Type DELETE to confirm</span>
            <input className="field" value={confirm} onChange={(e) => setConfirm(e.target.value)} placeholder="DELETE" />
          </label>
          {error && <p className="mt-1 font-mono text-[0.65rem] text-oxblood">{error}</p>}
          <button type="button" onClick={burn} disabled={confirm !== "DELETE" || burning} className="stamp stamp-solid mt-3 w-full text-[0.62rem] disabled:opacity-40">
            {burning ? "Burning…" : "Burn my file"}
          </button>
        </section>
      </div>
    </div>
  );
}
