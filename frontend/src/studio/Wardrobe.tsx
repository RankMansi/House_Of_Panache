import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";
import GarmentIcon from "../components/GarmentIcon";
import { api, CATEGORIES, photoSrc, type ClosetItem } from "../lib/api";

export const MAX_CLOSET = 10;

function TagCard({
  userId,
  item,
  onClose,
  onSaved,
  onRemoved,
}: {
  userId: string;
  item: ClosetItem;
  onClose: () => void;
  onSaved: (item: ClosetItem) => void;
  onRemoved: (itemId: string) => void;
}) {
  const [form, setForm] = useState({
    category: item.category || "",
    type: item.type || "",
    color: item.color || "",
    description: item.description || "",
    tags: item.style_tags || [],
  });
  const [tagDraft, setTagDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  function addTag() {
    const t = tagDraft.trim().toLowerCase();
    if (t && !form.tags.includes(t)) setForm((f) => ({ ...f, tags: [...f.tags, t] }));
    setTagDraft("");
  }

  async function save() {
    const changes: Partial<ClosetItem> = {};
    if (form.category && form.category !== item.category) changes.category = form.category;
    if (form.type.trim() !== (item.type || "")) changes.type = form.type.trim();
    if (form.color.trim() !== (item.color || "")) changes.color = form.color.trim();
    if (form.description.trim() !== (item.description || "")) changes.description = form.description.trim();
    if (JSON.stringify(form.tags) !== JSON.stringify(item.style_tags || [])) changes.style_tags = form.tags;
    if (!Object.keys(changes).length) return onClose();
    setBusy(true);
    setError(null);
    try {
      const saved = await api.editItem(userId, item.item_id, changes);
      onSaved({ ...item, ...saved });
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await api.deleteItem(userId, item.item_id);
      onRemoved(item.item_id);
      onClose();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  const src = photoSrc(item.photo_url);
  return (
    <motion.div
      className="fixed inset-0 z-50 flex items-center justify-center bg-darkroom/70 p-4"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      onClick={onClose}
    >
      <motion.div
        role="dialog"
        aria-modal="true"
        aria-label="Edit closet tag"
        initial={{ y: -60, rotate: -8 }}
        animate={{ y: 0, rotate: -1.5 }}
        exit={{ y: -40, opacity: 0 }}
        transition={{ type: "spring", stiffness: 260, damping: 18 }}
        onClick={(e) => e.stopPropagation()}
        className="relative w-full max-w-md bg-[#d9b98a] p-6 pt-10 text-ink shadow-2xl"
        style={{ clipPath: "polygon(12% 0, 88% 0, 100% 9%, 100% 100%, 0 100%, 0 9%)" }}
      >
        <span className="absolute left-1/2 top-3 h-4 w-4 -translate-x-1/2 rounded-full border-2 border-ink bg-paper" aria-hidden />
        <div className="flex gap-4">
          <div className="h-28 w-24 shrink-0 overflow-hidden bg-receipt p-1 paper-shadow">
            {src ? <img src={src} alt="" className="h-full w-full object-cover" /> : <GarmentIcon category={item.category} className="h-full w-full p-3" />}
          </div>
          <div className="min-w-0">
            <p className="label text-[0.6rem]">Tag · {item.item_id}</p>
            <h3 className="font-display text-2xl font-bold italic leading-tight">{[item.color, item.type].filter(Boolean).join(" ") || "Closet piece"}</h3>
            <p className="font-serif text-sm italic">The stylist's reading. Correct anything it got wrong.</p>
          </div>
        </div>

        <div className="mt-5 grid grid-cols-2 gap-4">
          <label className="col-span-2 sm:col-span-1">
            <span className="label text-[0.58rem]">Category</span>
            <select className="field" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
              {!form.category && <option value="">choose…</option>}
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>
          <label className="col-span-2 sm:col-span-1">
            <span className="label text-[0.58rem]">Type</span>
            <input className="field" value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value })} placeholder="jeans, cardigan…" />
          </label>
          <label className="col-span-2 sm:col-span-1">
            <span className="label text-[0.58rem]">Colour</span>
            <input className="field" value={form.color} onChange={(e) => setForm({ ...form, color: e.target.value })} />
          </label>
          <label className="col-span-2">
            <span className="label text-[0.58rem]">Description</span>
            <input className="field" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} maxLength={120} />
          </label>
          <div className="col-span-2">
            <span className="label text-[0.58rem]">Style tags</span>
            <div className="mt-1 flex flex-wrap items-center gap-1.5">
              {form.tags.map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setForm({ ...form, tags: form.tags.filter((x) => x !== t) })}
                  className="border border-ink bg-paper/60 px-2 py-0.5 font-mono text-xs hover:bg-oxblood hover:text-paper"
                  aria-label={`Remove tag ${t}`}
                >
                  {t} ✕
                </button>
              ))}
              <input
                className="field w-28 flex-1"
                value={tagDraft}
                onChange={(e) => setTagDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === ",") {
                    e.preventDefault();
                    addTag();
                  }
                }}
                onBlur={addTag}
                placeholder="add tag ↵"
              />
            </div>
          </div>
        </div>

        {error && <p className="mt-3 font-mono text-xs text-oxblood">{error}</p>}

        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-ink/40 pt-4">
          {confirming ? (
            <div className="flex items-center gap-2 font-serif italic">
              Take this off the rack?
              <button type="button" disabled={busy} onClick={remove} className="label text-[0.62rem] text-oxblood underline">
                Yes, remove
              </button>
              <button type="button" onClick={() => setConfirming(false)} className="label text-[0.62rem] underline">
                Keep
              </button>
            </div>
          ) : (
            <button type="button" onClick={() => setConfirming(true)} className="label text-[0.62rem] text-oxblood underline underline-offset-4">
              Remove from closet
            </button>
          )}
          <div className="flex gap-2">
            <button type="button" onClick={onClose} className="stamp text-[0.62rem]">
              Cancel
            </button>
            <button type="button" disabled={busy} onClick={save} className="stamp stamp-solid text-[0.62rem] disabled:opacity-50">
              {busy ? "Saving…" : "Save tag"}
            </button>
          </div>
        </div>
      </motion.div>
    </motion.div>
  );
}

interface Props {
  userId: string;
  closet: ClosetItem[];
  loading: boolean;
  onChange: (closet: ClosetItem[]) => void;
  onDropFiles: (files: File[]) => void;
}

export default function Wardrobe({ userId, closet, loading, onChange, onDropFiles }: Props) {
  const [editing, setEditing] = useState<ClosetItem | null>(null);
  const [over, setOver] = useState(false);
  const full = closet.length >= MAX_CLOSET;
  const empties = Math.max(0, MAX_CLOSET - closet.length);

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-end justify-between border-b-2 border-ink pb-2">
        <div>
          <p className="label text-[0.6rem] text-oxblood">Panel I · your closet</p>
          <h2 className="font-display text-2xl font-black">The Wardrobe</h2>
        </div>
        <p className="font-mono text-xs" aria-live="polite">
          <span className="text-lg font-bold">{closet.length}</span> / {MAX_CLOSET} hangers
        </p>
      </header>

      <div className="scrollbar-thin -mx-1 flex-1 overflow-y-auto px-1 py-4">
        {loading && !closet.length ? (
          <p className="font-mono text-xs text-ink-soft">Unlocking the wardrobe…</p>
        ) : (
          <ul className="grid grid-cols-2 gap-3">
            {closet.map((item, i) => {
              const src = photoSrc(item.photo_url);
              return (
                <li key={item.item_id}>
                  <button
                    type="button"
                    onClick={() => setEditing(item)}
                    className="group w-full bg-ink p-1.5 pb-2 text-left transition-transform hover:-translate-y-0.5"
                    title="Edit tags"
                  >
                    <div className="aspect-square overflow-hidden bg-paper-deep">
                      {src ? (
                        <img src={src} alt={item.description || item.type || "closet piece"} loading="lazy" className="sepia-photo h-full w-full object-cover" />
                      ) : (
                        <GarmentIcon category={item.category} className="h-full w-full p-5 text-ink-soft" />
                      )}
                    </div>
                    <div className="mt-1.5 flex items-center justify-between font-mono text-[0.6rem] text-[#e9c98a]">
                      <span>{String(i + 1).padStart(2, "0")}A</span>
                      <span className="uppercase">{item.category || "?"}</span>
                    </div>
                    <p className="line-clamp-1 font-mono text-[0.68rem] text-paper">{[item.color, item.type].filter(Boolean).join(" ") || "untagged"}</p>
                  </button>
                </li>
              );
            })}
            {Array.from({ length: empties }, (_, i) => (
              <li key={`empty-${i}`} className="flex aspect-[4/5] items-center justify-center border border-dashed border-ink/40" aria-hidden>
                <svg viewBox="0 0 48 32" className="w-12 text-ink/30" fill="none" stroke="currentColor" strokeWidth="1.5">
                  <path d="M24 10 v-3 a4 4 0 1 1 4 -4 M24 10 L4 26 h40 z" />
                </svg>
              </li>
            ))}
          </ul>
        )}
      </div>

      <label
        onDragOver={(e) => {
          e.preventDefault();
          if (!full) setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          if (!full) onDropFiles(Array.from(e.dataTransfer.files));
        }}
        className={`mt-2 block cursor-pointer border-2 border-dashed p-4 text-center transition-colors ${
          full ? "cursor-not-allowed border-ink/30 bg-paper-deep/50 text-ink-soft" : over ? "border-oxblood bg-oxblood/10" : "border-ink bg-darkroom text-paper hover:bg-[#241c15]"
        }`}
      >
        <input
          type="file"
          accept="image/jpeg,image/png,image/webp,.heic,.heif"
          multiple
          className="sr-only"
          disabled={full}
          onChange={(e) => {
            onDropFiles(Array.from(e.target.files || []));
            e.target.value = "";
          }}
        />
        <p className="label text-[0.62rem] text-mustard">The darkroom</p>
        {full ? (
          <p className="mt-1 font-serif text-sm italic">The rack is full. Remove a piece to add more.</p>
        ) : (
          <>
            <p className="mt-1 font-display text-lg italic">Develop new pieces</p>
            <p className="font-mono text-[0.65rem] opacity-80">Upload closet photos here. One garment each. JPEG, PNG or WebP.</p>
          </>
        )}
      </label>

      <AnimatePresence>
        {editing && (
          <TagCard
            userId={userId}
            item={editing}
            onClose={() => setEditing(null)}
            onSaved={(saved) => onChange(closet.map((c) => (c.item_id === saved.item_id ? { ...saved, photo_url: c.photo_url } : c)))}
            onRemoved={(id) => onChange(closet.filter((c) => c.item_id !== id))}
          />
        )}
      </AnimatePresence>
    </div>
  );
}
