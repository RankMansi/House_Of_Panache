import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import ListingCard from "../components/ListingCard";
import OutfitSpread from "../components/OutfitSpread";
import type { ChatResult, Outfit } from "../lib/api";
import { MAX_IMAGES, type PreparedImage } from "../lib/images";
import { Measurements, type Prefs } from "./MyCard";

export interface TickerLine {
  tool: string;
  label: string;
  ok?: boolean;
}

export type Message =
  | { id: string; role: "user"; text: string; images: string[]; at: number }
  | { id: string; role: "assistant"; result: ChatResult; lines: TickerLine[]; at: number }
  | { id: string; role: "error"; text: string; at: number };

export interface Attachment extends PreparedImage {
  error?: string;
}

export type Intent = "closet" | "moodboard";

const STARTERS = [
  "Find me a 70s suede jacket under $60",
  "A mens vintage denim jacket under $70",
  "Something y2k for brunch, under $50",
  "A full outfit for a winter wedding, budget $120",
];

// quick replies that fit the last answer: budget answers under a budget question, ways to
// change the outfits under outfits, nothing under anything else (a refusal, a question)
const BUDGET_REPLIES = ["Under $50", "Under $100", "Under $200", "No budget"];
const OUTFIT_REPLIES = ["Show me more", "Something else", "More formal", "More casual", "Cheaper"];
const ASKS_BUDGET = /\b(budget|spend|price range)\b[^.!?\n]*\?/i;

function quickReplies(message: Message | undefined): string[] {
  if (!message || message.role !== "assistant") return [];
  if (ASKS_BUDGET.test(message.result.reply)) return BUDGET_REPLIES;
  return message.result.outfits.length || message.result.listings.length ? OUTFIT_REPLIES : [];
}

function TypeLine({ text }: { text: string }) {
  const [n, setN] = useState(0);
  useEffect(() => {
    if (n >= text.length) return;
    const t = setTimeout(() => setN((v) => v + 1), 18);
    return () => clearTimeout(t);
  }, [n, text]);
  return <>{text.slice(0, n)}</>;
}

function Dispatch({ lines, live }: { lines: TickerLine[]; live: boolean }) {
  if (!lines.length && !live) return null;
  return (
    <div className="border-l-2 border-mustard bg-darkroom/95 px-4 py-3 font-mono text-[0.75rem] text-paper shadow-inner">
      <p className="label mb-1.5 text-[0.62rem] text-mustard">Agent progress · each step the stylist takes, live</p>
      <ul className="space-y-1">
        {lines.map((l, i) => {
          const running = l.ok === undefined && live;
          return (
            <li key={i} className="flex items-center justify-between gap-3">
              <span className={running ? "cursor-blink" : ""}>
                <span className="mr-2 text-mustard">{i + 1}</span>
                {running ? <TypeLine text={l.label + "…"} /> : l.label}
                <span className="ml-2 text-[0.6rem] opacity-60">{l.tool}</span>
              </span>
              {l.ok === true && <span className="border border-[#a9b892] px-1.5 text-[0.55rem] tracking-widest text-[#a9b892]">✓ DONE</span>}
              {l.ok === false && <span className="border border-[#e0826d] px-1.5 text-[0.55rem] tracking-widest text-[#e0826d]">✗ SNAG</span>}
            </li>
          );
        })}
        {live && !lines.length && <li className="cursor-blink">Starting: reading your closet and style</li>}
      </ul>
    </div>
  );
}

function Note({ tone, children }: { tone: "ox" | "plain"; children: React.ReactNode }) {
  return (
    <div
      className={`relative border px-4 py-2.5 font-mono text-[0.72rem] leading-relaxed shadow-sm ${
        tone === "ox" ? "border-oxblood bg-oxblood/10 text-oxblood" : "border-ink/40 bg-paper-deep/70 text-ink"
      }`}
    >
      <span className="absolute -top-1.5 left-4 h-3 w-3 rounded-full bg-oxblood shadow" aria-hidden />
      {children}
    </div>
  );
}

function Reply({
  message,
  closetPhotos,
  onFeedback,
  onReupload,
}: {
  message: Extract<Message, { role: "assistant" }>;
  closetPhotos: Record<string, string | null | undefined>;
  onFeedback: (outfit: Outfit, rating: "up" | "down", note: string) => Promise<void>;
  onReupload: () => void;
}) {
  const r = message.result;
  const paragraphs = r.reply.split(/\n{2,}/).filter((p) => p.trim());
  const loose = !r.outfits.length && r.listings.length > 0;
  return (
    <div className="space-y-4">
      <Dispatch lines={message.lines} live={false} />
      {(r.search_source === "fallback_dataset" || r.hit_tool_limit || r.upload_errors?.length || r.closet_photo_errors?.length) && (
        <div className="space-y-2">
          {r.search_source === "fallback_dataset" && (
            <Note tone="ox">WIRE DOWN: the live catalog didn't answer, so these are sample listings, not real ones.</Note>
          )}
          {r.hit_tool_limit && <Note tone="plain">The stylist ran out of errands for this one. Ask again to keep going.</Note>}
          {r.upload_errors?.map((e) => (
            <Note key={e.image_id} tone="ox">
              Photo {e.position} skipped: {e.reason}
            </Note>
          ))}
          {!!r.closet_photo_errors?.length && (
            <Note tone="ox">
              <ul className="space-y-0.5">
                {r.closet_photo_errors.map((e) => (
                  <li key={e.image_id}>
                    {e.image_id}: {e.reason}
                  </li>
                ))}
              </ul>
              <button type="button" onClick={onReupload} className="label mt-2 border border-oxblood px-2 py-1 text-[0.58rem] hover:bg-oxblood hover:text-paper">
                Retake / re-upload
              </button>
            </Note>
          )}
        </div>
      )}
      <article className="max-w-2xl">
        <p className="label mb-1 text-[0.58rem] text-oxblood">
          The stylist · {new Date(message.at).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}
        </p>
        <div className="space-y-3 font-serif text-[1.08rem] leading-relaxed">
          {paragraphs.map((p, i) => (
            <p key={i} className="whitespace-pre-line">
              {p}
            </p>
          ))}
        </div>
      </article>
      {r.outfits.map((o, i) => (
        <OutfitSpread key={o.title + i} outfit={o} index={i} closetPhotos={closetPhotos} onFeedback={(rating, note) => onFeedback(o, rating, note)} />
      ))}
      {loose && (
        <section className="sheet p-5">
          <p className="label text-oxblood">Loose finds</p>
          <div className="mt-3 grid grid-cols-2 gap-4 sm:grid-cols-3">
            {r.listings.map((l) => (
              <ListingCard key={l.id} listing={l} compact />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

interface Props {
  thread: Message[];
  busy: boolean;
  liveLines: TickerLine[];
  closetPhotos: Record<string, string | null | undefined>;
  text: string;
  setText: (t: string) => void;
  attachments: Attachment[];
  removeAttachment: (key: string) => void;
  intent: Intent;
  setIntent: (i: Intent) => void;
  prefs: Prefs;
  setPrefs: (p: Prefs) => void;
  composerError: string | null;
  onSend: (text?: string) => void;
  onPickFiles: () => void;
  onFeedback: (outfit: Outfit, rating: "up" | "down", note: string) => Promise<void>;
  onNewFitting: () => void;
}

export default function FittingRoom(props: Props) {
  const { thread, busy, liveLines, text, setText, attachments, intent, prefs } = props;
  const endRef = useRef<HTMLDivElement>(null);
  const quick = quickReplies(thread[thread.length - 1]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [thread.length, liveLines.length, busy]);

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-end justify-between gap-3 border-b-2 border-ink pb-2">
        <div>
          <p className="label text-[0.6rem] text-oxblood">Panel II · chat and outfits</p>
          <h2 className="font-display text-2xl font-black">The Fitting Room</h2>
        </div>
        <button type="button" onClick={props.onNewFitting} disabled={busy || !thread.length} className="stamp text-[0.58rem] disabled:opacity-40" title="Start a fresh conversation">
          New fitting
        </button>
      </header>

      <div className="scrollbar-thin -mx-2 flex-1 space-y-6 overflow-y-auto px-2 py-5" aria-live="polite">
        {!thread.length && !busy && (
          <div className="mx-auto max-w-xl py-6 text-center">
            <p className="font-deco text-3xl">The fitting room is open</p>
            <p className="mt-2 font-serif text-lg italic text-ink-soft">
              Tell the stylist where you're going. Add closet photos in the darkroom, or attach a moodboard with the paperclip.
            </p>
            <div className="mt-6 flex flex-wrap justify-center gap-2">
              {STARTERS.map((s) => (
                <button key={s} type="button" onClick={() => setText(s)} className="border border-ink bg-receipt px-3 py-1.5 font-mono text-xs hover:bg-ink hover:text-paper">
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {thread.map((m, idx) => {
          if (m.role === "user") {
            const developing = busy && idx === thread.length - 1;
            return (
              <motion.div key={m.id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="ml-auto max-w-[85%] text-right">
                {!!m.images.length && (
                  <div className="mb-2 flex flex-wrap justify-end gap-2">
                    {m.images.map((src, i) => (
                      <div key={i} className="bg-receipt p-1 pb-3 paper-shadow" style={{ transform: `rotate(${i % 2 ? 2 : -2}deg)` }}>
                        <img src={src} alt={`attachment ${i + 1}`} className={`h-20 w-20 object-cover ${developing ? "developing" : "sepia-photo"}`} />
                      </div>
                    ))}
                  </div>
                )}
                <p className="inline-block whitespace-pre-line bg-ink px-4 py-2.5 text-left font-mono text-sm text-paper shadow-md">{m.text}</p>
              </motion.div>
            );
          }
          if (m.role === "error") {
            return (
              <Note key={m.id} tone="ox">
                {m.text}
              </Note>
            );
          }
          return (
            <motion.div key={m.id} initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
              <Reply message={m} closetPhotos={props.closetPhotos} onFeedback={props.onFeedback} onReupload={props.onPickFiles} />
            </motion.div>
          );
        })}

        {busy && <Dispatch lines={liveLines} live />}

        {quick.length > 0 && !busy && (
          <div className="flex flex-wrap gap-2">
            {quick.map((q) => (
              <button key={q} type="button" onClick={() => props.onSend(q)} className="label border border-ink px-3 py-1.5 text-[0.6rem] hover:bg-ink hover:text-paper">
                {q}
              </button>
            ))}
          </div>
        )}
        <div ref={endRef} />
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          props.onSend();
        }}
        className="border-t-2 border-ink bg-paper pt-3"
      >
        <AnimatePresence>
          {attachments.length > 0 && (
            <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="mb-3 overflow-hidden">
              <div className="mb-2 flex flex-wrap items-center gap-3">
                <span className="label text-[0.58rem]">These photos are</span>
                <div className="inline-flex border border-ink font-mono text-[0.68rem]" role="radiogroup" aria-label="What the photos are">
                  {(["closet", "moodboard"] as Intent[]).map((i) => (
                    <button
                      key={i}
                      type="button"
                      role="radio"
                      aria-checked={intent === i}
                      onClick={() => props.setIntent(i)}
                      className={`px-3 py-1 ${intent === i ? "bg-ink text-paper" : ""}`}
                    >
                      {i === "closet" ? "Closet pieces" : "Moodboard"}
                    </button>
                  ))}
                </div>
                <span className="font-mono text-[0.62rem] text-ink-soft">
                  {attachments.length}/{MAX_IMAGES}
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                {attachments.map((a) => (
                  <div key={a.key} className="relative">
                    <img src={a.dataUrl} alt={a.name} className={`h-16 w-16 border object-cover ${a.error ? "border-2 border-oxblood opacity-60" : "border-ink"}`} title={a.error || a.name} />
                    <button
                      type="button"
                      onClick={() => props.removeAttachment(a.key)}
                      className="absolute -right-1.5 -top-1.5 flex h-5 w-5 items-center justify-center rounded-full bg-ink text-[0.6rem] text-paper"
                      aria-label={`Remove ${a.name}`}
                    >
                      ✕
                    </button>
                    {a.error && <p className="mt-0.5 w-24 font-mono text-[0.55rem] leading-tight text-oxblood">{a.error}</p>}
                  </div>
                ))}
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        <div className="flex items-end gap-2">
          <button
            type="button"
            onClick={props.onPickFiles}
            disabled={busy}
            className="mb-1 flex h-10 w-10 shrink-0 items-center justify-center border border-ink hover:bg-ink hover:text-paper disabled:opacity-40"
            aria-label="Attach photos"
            title="Attach closet photos or a moodboard"
          >
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
              <path d="M20 11.5 12.4 19a5 5 0 0 1-7.1-7.1l8-8a3.4 3.4 0 0 1 4.8 4.8l-8 8a1.7 1.7 0 0 1-2.4-2.4L15 7" />
            </svg>
          </button>
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                props.onSend();
              }
            }}
            rows={2}
            placeholder={attachments.length ? (intent === "closet" ? "Add these to my closet." : "This is my moodboard. Find me pieces like this.") : "Try: y2k top for brunch, under $50"}
            className="min-h-[52px] flex-1 resize-none border border-ink bg-receipt px-3 py-2 font-mono text-sm outline-none focus:border-oxblood"
            aria-label="Message the stylist"
          />
          <button type="submit" disabled={busy || (!text.trim() && !attachments.some((a) => !a.error))} className="stamp stamp-solid mb-1 text-[0.62rem] disabled:opacity-40">
            {busy ? "Sending…" : "Send"}
          </button>
        </div>
        <div data-tour="budget-size" className="mt-2 hidden flex-wrap items-end justify-between gap-2 sm:flex">
          <Measurements prefs={prefs} onChange={props.setPrefs} compact />
          <span className="hidden font-mono text-[0.6rem] text-ink-soft sm:inline">Enter to send · Shift+Enter for a new line</span>
        </div>
        {props.composerError && <p className="mt-2 font-mono text-[0.7rem] text-oxblood">{props.composerError}</p>}
      </form>
    </div>
  );
}
