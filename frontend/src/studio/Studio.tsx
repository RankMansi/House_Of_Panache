import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError, streamChat, type ChatRequest, type ClosetItem, type HistoryTurn, type Outfit, type UploadError, type UserRecord } from "../lib/api";
import { ImageRejected, MAX_IMAGES, prepareImage } from "../lib/images";
import { forgetUser, getUser } from "../lib/user";
import FittingRoom, { type Attachment, type Intent, type Message, type TickerLine } from "./FittingRoom";
import MembershipCard from "./MembershipCard";
import MyCard, { budgetError, type Prefs } from "./MyCard";
import Tour, { TOUR_KEY } from "./Tour";
import Wardrobe from "./Wardrobe";

type Tab = "wardrobe" | "fitting" | "card";

const threadKey = (id: string) => `panache_thread_${id}`;

function loadThread(id: string): Message[] {
  try {
    return JSON.parse(localStorage.getItem(threadKey(id)) || "[]");
  } catch {
    return [];
  }
}

const INTENT_HINT: Record<Intent, { said: RegExp; hint: string }> = {
  closet: { said: /closet|wardrobe/i, hint: "Add these to my closet." },
  moodboard: { said: /moodboard|mood board|inspo|inspiration/i, hint: "This is my moodboard." },
};

function historyFrom(thread: Message[]): HistoryTurn[] {
  const turns: HistoryTurn[] = [];
  for (const m of thread) {
    if (m.role === "user") turns.push({ role: "user", content: m.text });
    else if (m.role === "assistant") turns.push({ role: "assistant", content: m.result.reply });
  }
  return turns.slice(-20);
}

const SHOP_FOR_KEY = "panache-shop-for";
function savedShopFor(): Prefs["shopFor"] {
  try {
    const v = localStorage.getItem(SHOP_FOR_KEY);
    return v === "womens" || v === "mens" ? v : "";
  } catch {
    return "";
  }
}

export default function Studio() {
  const [user, setUser] = useState(getUser);
  const [record, setRecord] = useState<UserRecord | null>(null);
  const [closet, setCloset] = useState<ClosetItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [prefs, setPrefs] = useState<Prefs>(() => ({ budget: "", size: "", shopFor: savedShopFor() }));
  useEffect(() => {
    try {
      localStorage.setItem(SHOP_FOR_KEY, prefs.shopFor);
    } catch {
      // storage can be blocked; the choice then lasts for this visit only
    }
  }, [prefs.shopFor]);
  const [thread, setThread] = useState<Message[]>(() => (user ? loadThread(user.id) : []));
  const [busy, setBusy] = useState(false);
  const [liveLines, setLiveLines] = useState<TickerLine[]>([]);
  const [text, setText] = useState("");
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [intent, setIntent] = useState<Intent>("closet");
  const [composerError, setComposerError] = useState<string | null>(null);
  const [online, setOnline] = useState<boolean | null>(null);
  const [tab, setTab] = useState<Tab>("fitting");
  // the guided tour opens by itself the first time, and again from the header button
  const [tour, setTour] = useState(() => {
    try {
      return localStorage.getItem(TOUR_KEY) !== "1";
    } catch {
      return true;
    }
  });
  const fileRef = useRef<HTMLInputElement>(null);
  const [params, setParams] = useSearchParams();

  useEffect(() => {
    const prompt = params.get("prompt");
    if (prompt) {
      setText(prompt);
      setParams({}, { replace: true });
    }
  }, [params, setParams]);

  useEffect(() => {
    let alive = true;
    const ping = () =>
      api
        .health()
        .then(() => alive && setOnline(true))
        .catch(() => alive && setOnline(false));
    ping();
    const t = setInterval(ping, 30_000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);

  const refreshRecord = useCallback(
    async (fillPrefs = false) => {
      if (!user) return;
      try {
        const r = await api.getUser(user.id);
        setRecord(r);
        setCloset(r.closet);
        if (fillPrefs) {
          setPrefs((p) => ({
            ...p,
            budget: r.preferences?.budget_max != null ? String(r.preferences.budget_max) : "",
            size: r.preferences?.size || "",
            shopFor: r.preferences?.shop_for === "womens" || r.preferences?.shop_for === "mens" ? r.preferences.shop_for : p.shopFor,
          }));
        }
      } catch (e) {
        setComposerError((e as Error).message);
      } finally {
        setLoading(false);
      }
    },
    [user],
  );

  useEffect(() => {
    if (!user) return;
    setLoading(true);
    setThread(loadThread(user.id));
    refreshRecord(true);
  }, [user, refreshRecord]);

  useEffect(() => {
    if (!user) return;
    const slim = thread.map((m) => (m.role === "user" ? { ...m, images: [] } : m));
    try {
      localStorage.setItem(threadKey(user.id), JSON.stringify(slim.slice(-30)));
    } catch {
      /* storage full: the thread just won't survive a reload */
    }
  }, [thread, user]);

  const closetPhotos = useMemo(() => Object.fromEntries(closet.map((c) => [c.item_id, c.photo_url])), [closet]);

  async function addFiles(files: File[], forceIntent?: Intent) {
    if (!files.length) return;
    if (forceIntent) setIntent(forceIntent);
    setComposerError(null);
    const room = MAX_IMAGES - attachments.length;
    if (room <= 0) {
      setComposerError(`At most ${MAX_IMAGES} photos per message.`);
      return;
    }
    const problems: string[] = [];
    const ready: Attachment[] = [];
    for (const file of files.slice(0, room)) {
      try {
        ready.push(await prepareImage(file));
      } catch (e) {
        problems.push(`${file.name}: ${e instanceof ImageRejected ? e.message : "could not be read."}`);
      }
    }
    if (files.length > room) problems.push(`Only ${MAX_IMAGES} photos fit in one message; the rest were left out.`);
    setAttachments((a) => [...a, ...ready]);
    if (problems.length) setComposerError(problems.join(" "));
    setTab("fitting");
  }

  async function send(quick?: string) {
    if (!user || busy) return;
    let budget = prefs.budget;
    if (quick === "No budget") {
      budget = "";
      setPrefs((p) => ({ ...p, budget: "" }));
    }
    const bErr = budgetError(budget);
    if (bErr) {
      setComposerError(bErr);
      return;
    }
    const usable = quick ? [] : attachments.filter((a) => !a.error);
    let message = (quick ?? text).trim();
    if (usable.length) {
      const { said, hint } = INTENT_HINT[intent];
      if (!said.test(message)) message = message ? `${message}\n${hint}` : hint;
    }
    if (!message) return;

    const body: ChatRequest = {
      user_id: user.id,
      message,
      budget_max: budget.trim() ? Number(budget) : null,
      size: prefs.size.trim() ? prefs.size.trim() : null,
      shop_for: prefs.shopFor || null,
      history: historyFrom(thread),
      images: usable.map((a, i) => ({ id: `photo${i + 1}`, data: a.dataUrl })),
    };

    const userMsg: Message = { id: crypto.randomUUID(), role: "user", text: message, images: usable.map((a) => a.dataUrl), at: Date.now() };
    const savedText = text;
    const savedAttachments = attachments;
    setThread((t) => [...t, userMsg]);
    if (!quick) {
      setText("");
      setAttachments([]);
    }
    setComposerError(null);
    setBusy(true);
    setLiveLines([]);
    setTab("fitting");

    const lines: TickerLine[] = [];
    try {
      const result = await streamChat(body, (event) => {
        if (event.type === "tool_start") {
          lines.push({ tool: event.tool, label: event.label });
        } else if (event.type === "tool_end") {
          const open = [...lines].reverse().find((l) => l.tool === event.tool && l.ok === undefined);
          if (open) open.ok = event.ok;
        } else return;
        setLiveLines(lines.map((l) => ({ ...l })));
      });
      setThread((t) => [...t, { id: crypto.randomUUID(), role: "assistant", result, lines: lines.map((l) => ({ ...l })), at: Date.now() }]);
      setCloset(result.closet);
      refreshRecord();
    } catch (e) {
      setThread((t) => t.filter((m) => m.id !== userMsg.id));
      if (!quick) {
        setText(savedText);
        const detail = e instanceof ApiError ? (e.detail as { upload_errors?: UploadError[] } | null) : null;
        if (detail && typeof detail === "object" && detail.upload_errors) {
          const byPosition = new Map(detail.upload_errors.map((u) => [u.position, u.reason]));
          let pos = 0;
          setAttachments(savedAttachments.map((a) => (a.error ? a : { ...a, error: byPosition.get(++pos) })));
        } else {
          setAttachments(savedAttachments);
        }
      }
      setComposerError((e as Error).message);
    } finally {
      setBusy(false);
      setLiveLines([]);
    }
  }

  async function feedback(outfit: Outfit, rating: "up" | "down", note: string) {
    if (!user) return;
    const titles = outfit.listings.length
      ? outfit.listings.map((l) => l.title)
      : outfit.closet_items.map((c) => c.description || [c.color, c.type].filter(Boolean).join(" ")).filter(Boolean);
    await api.feedback({
      user_id: user.id,
      rating,
      outfit_title: outfit.title,
      listing_ids: outfit.listings.map((l) => l.id),
      titles,
      ...(note ? { note } : {}),
    });
    refreshRecord();
  }

  function newFitting() {
    setThread([]);
    setComposerError(null);
  }

  function leave(deleteThread: boolean) {
    if (user && deleteThread) localStorage.removeItem(threadKey(user.id));
    forgetUser();
    setUser(null);
    setRecord(null);
    setCloset([]);
    setThread([]);
    setPrefs({ budget: "", size: "", shopFor: "" });
  }

  if (!user) return <MembershipCard onAdmit={setUser} />;

  const panel = (t: Tab) => `${tab === t ? "flex" : "hidden"} lg:flex sheet min-h-0 flex-col p-4 sm:p-5`;

  return (
    <div className="flex h-[100dvh] flex-col">
      <input
        ref={fileRef}
        type="file"
        accept="image/jpeg,image/png,image/webp,.heic,.heif"
        multiple
        className="sr-only"
        onChange={(e) => {
          addFiles(Array.from(e.target.files || []));
          e.target.value = "";
        }}
      />
      <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-[#2c241c] px-4 text-paper">
        <Link to="/" className="label shrink-0 text-[0.6rem] text-paper/80 hover:text-mustard" aria-label="Back to the Gazette">
          ← <span className="hidden sm:inline">The Gazette</span>
        </Link>
        <h1 className="whitespace-nowrap font-deco text-lg tracking-wide sm:text-2xl">
          The Atelier <span className="hidden font-serif text-sm italic text-paper/60 sm:inline">· House of Panache</span>
        </h1>
        <div className="flex items-center gap-4">
          <button type="button" onClick={() => setTour(true)} className="border border-mustard px-2 py-0.5 font-mono text-[0.68rem] text-mustard hover:bg-mustard hover:text-darkroom">
            ? How it works
          </button>
          <span className="hidden items-center gap-1.5 font-mono text-[0.62rem] sm:flex" title={online === false ? "Can't reach the API server" : "API server reachable"}>
            <span className={`h-2 w-2 rounded-full ${online === false ? "bg-[#e0826d]" : online ? "bg-[#a9b892]" : "bg-paper/40"}`} />
            {online === false ? "Wire down" : "Wire live"}
          </span>
          <span className="flex items-center gap-2 whitespace-nowrap font-mono text-[0.68rem]">
            <span className="hidden sm:inline">Card:</span>
            <span className="max-w-[90px] truncate text-mustard sm:max-w-[160px]">{user.name}</span>
            <button type="button" onClick={() => leave(false)} className="underline underline-offset-2 opacity-70 hover:opacity-100">
              Switch<span className="hidden sm:inline"> card</span>
            </button>
          </span>
        </div>
      </header>

      {online === false && (
        <p className="bg-oxblood px-4 py-1.5 text-center font-mono text-[0.7rem] text-paper">
          The wire is down: can't reach the stylist's server. Start it with <code>uvicorn server:app --port 8000</code>.
        </p>
      )}

      <main className="grid min-h-0 flex-1 gap-3 p-3 pb-16 lg:grid-cols-[290px_minmax(0,1fr)_310px] lg:pb-3">
        <section className={panel("wardrobe")} aria-label="Wardrobe">
          <Wardrobe userId={user.id} closet={closet} loading={loading} onChange={setCloset} onDropFiles={(files) => addFiles(files, "closet")} />
        </section>
        <section className={panel("fitting")} aria-label="Fitting room">
          <FittingRoom
            thread={thread}
            busy={busy}
            liveLines={liveLines}
            closetPhotos={closetPhotos}
            text={text}
            setText={setText}
            attachments={attachments}
            removeAttachment={(key) => setAttachments((a) => a.filter((x) => x.key !== key))}
            intent={intent}
            setIntent={setIntent}
            prefs={prefs}
            setPrefs={setPrefs}
            composerError={composerError}
            onSend={send}
            onPickFiles={() => fileRef.current?.click()}
            onFeedback={feedback}
            onNewFitting={newFitting}
          />
        </section>
        <section className={panel("card")} aria-label="My card">
          <MyCard userId={user.id} name={user.name} record={record} prefs={prefs} onPrefs={setPrefs} onBurned={() => leave(true)} />
        </section>
      </main>

      {tour && <Tour onClose={() => setTour(false)} />}

      <nav className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-3 border-t border-ink bg-paper lg:hidden" aria-label="Studio panels">
        {(
          [
            ["wardrobe", `Wardrobe · ${closet.length}`],
            ["fitting", "Fitting Room"],
            ["card", "My Card"],
          ] as [Tab, string][]
        ).map(([t, label]) => (
          <button key={t} type="button" onClick={() => setTab(t)} className={`label py-3 text-[0.62rem] ${tab === t ? "bg-ink text-paper" : ""}`} aria-current={tab === t}>
            {label}
          </button>
        ))}
      </nav>
    </div>
  );
}
