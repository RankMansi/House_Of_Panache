import { useCallback, useEffect, useLayoutEffect, useState } from "react";

// A short guided tour of the Studio: everything dims, one area is lit, and a card says what it is.
const STOPS: { target: string | null; title: string; body: string }[] = [
  {
    target: null,
    title: "Welcome to your Studio",
    body: "This is where you build your closet and get outfits. Here is a 30-second tour.",
  },
  {
    target: '[aria-label="Wardrobe"]',
    title: "Left: your closet",
    body: "Upload photos of clothes you already own, one garment per photo, up to ten. The stylist tags each piece and uses them in your outfits for free.",
  },
  {
    target: '[aria-label="Fitting room"]',
    title: "Middle: chat and outfits",
    body: "Your results show up here. First an Agent progress box lists every step the stylist takes, live. Then come the outfit cards with prices, real shop links and a receipt.",
  },
  {
    target: 'textarea[aria-label="Message the stylist"]',
    title: "Search here",
    body: "Type the occasion and your budget, for example: y2k top for brunch, under $50. Press Enter to send. The paperclip sends photos.",
  },
  {
    target: '[data-tour="budget-size"]',
    title: "Set your budget, size and section",
    body: "Three boxes under the search bar. Budget is the most you want to spend on the whole outfit. Size is your size, for example M. Shop for picks womenswear, menswear or all. If you did not say them in your message, fill them in here and the stylist uses them for every search. Empty a box to clear it.",
  },
  {
    target: '[aria-label="My card"]',
    title: "Right: your style profile",
    body: "The stylist learns your style from your closet and chats. Your budget, size and section live here, and so does everything you mark ♥ or ✗.",
  },
];

const CARD_W = 340;
const PAD = 8;

type Box = { top: number; left: number; width: number; height: number };

export const TOUR_KEY = "panache-tour-seen";

export default function Tour({ onClose }: { onClose: () => void }) {
  const [i, setI] = useState(0);
  const [box, setBox] = useState<Box | null>(null);
  const stop = STOPS[i];
  const last = i === STOPS.length - 1;

  const measure = useCallback(() => {
    const el = stop.target ? (document.querySelector(stop.target) as HTMLElement | null) : null;
    const r = el?.getBoundingClientRect();
    if (!r || r.width === 0 || r.height === 0) return setBox(null);
    setBox({ top: r.top - PAD, left: r.left - PAD, width: r.width + PAD * 2, height: r.height + PAD * 2 });
  }, [stop.target]);

  useLayoutEffect(() => {
    measure();
  }, [measure]);

  useEffect(() => {
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [measure]);

  const finish = useCallback(() => {
    try {
      localStorage.setItem(TOUR_KEY, "1");
    } catch {
      // private windows may block storage; the tour simply shows again next time
    }
    onClose();
  }, [onClose]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") finish();
      if (e.key === "ArrowRight") setI((n) => Math.min(STOPS.length - 1, n + 1));
      if (e.key === "ArrowLeft") setI((n) => Math.max(0, n - 1));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [finish]);

  const vw = window.innerWidth;
  const vh = window.innerHeight;
  // where the lit area sits, and where the card goes next to it
  const lit: Box = box ?? { top: vh / 2, left: vw / 2, width: 0, height: 0 };
  let cardLeft = (vw - CARD_W) / 2;
  let cardTop = vh / 2 - 110;
  if (box) {
    const mid = box.left + box.width / 2;
    if (box.height < 140) {
      // a small target such as the search box: card goes above it
      cardLeft = Math.min(Math.max(16, mid - CARD_W / 2), vw - CARD_W - 16);
      cardTop = Math.max(16, box.top - 230);
    } else if (mid < vw / 3) {
      cardLeft = Math.min(box.left + box.width + 18, vw - CARD_W - 16);
      cardTop = Math.max(16, box.top + 40);
    } else if (mid > (vw * 2) / 3) {
      cardLeft = Math.max(16, box.left - CARD_W - 18);
      cardTop = Math.max(16, box.top + 40);
    } else {
      cardLeft = Math.min(Math.max(16, mid - CARD_W / 2), vw - CARD_W - 16);
      cardTop = Math.max(16, box.top + 90);
    }
  }

  return (
    <div className="fixed inset-0 z-[60]" role="dialog" aria-modal="true" aria-label="Studio tour">
      {/* catches clicks so the page underneath stays still during the tour */}
      <div className="absolute inset-0" onClick={() => (last ? finish() : setI(i + 1))} />
      <div
        className="pointer-events-none absolute rounded-sm"
        style={{
          top: lit.top,
          left: lit.left,
          width: lit.width,
          height: lit.height,
          boxShadow: "0 0 0 9999px rgba(21,17,13,0.8)",
          outline: box ? "3px solid #c8963e" : "none",
          transition: "top .45s ease, left .45s ease, width .45s ease, height .45s ease",
        }}
      />
      <div
        className="absolute border-2 border-ink bg-paper p-4 shadow-2xl"
        style={{ width: CARD_W, maxWidth: "calc(100vw - 32px)", left: cardLeft, top: cardTop, transition: "top .45s ease, left .45s ease" }}
      >
        <p className="label text-[0.6rem] text-oxblood">
          Tour · {i + 1} of {STOPS.length}
        </p>
        <h3 className="mt-1 font-display text-2xl font-black leading-tight">{stop.title}</h3>
        <p className="mt-2 font-serif text-[1rem] leading-snug text-ink-soft">{stop.body}</p>
        <div className="mt-4 flex items-center justify-between gap-2">
          <button type="button" onClick={finish} className="label text-[0.62rem] underline underline-offset-2 opacity-70 hover:opacity-100">
            Skip tour
          </button>
          <div className="flex gap-2">
            {i > 0 && (
              <button type="button" onClick={() => setI(i - 1)} className="stamp text-xs">
                Back
              </button>
            )}
            <button type="button" onClick={() => (last ? finish() : setI(i + 1))} className="stamp stamp-solid text-xs" autoFocus>
              {last ? "Start styling" : "Next →"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
