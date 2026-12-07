import { motion } from "framer-motion";
import { Polaroid } from "../components/OutfitSpread";
import Receipt, { BudgetGlass } from "../components/Receipt";
import type { Outfit } from "../lib/api";
import { money } from "../lib/format";
import { SPECIMEN_ART } from "./art";

const SPECIMEN: Outfit = {
  title: "Outfit 1",
  why: "Your light-wash low-rise jeans and white sneakers already do the heavy lifting. A pink baby tee finishes the Y2K brunch look for well under budget.",
  closet_items: [
    { item_id: "demo-jeans", category: "bottom", type: "jeans", color: "light blue", style_tags: ["y2k"], photo_url: SPECIMEN_ART.jeans },
    { item_id: "demo-sneakers", category: "shoes", type: "sneakers", color: "white", style_tags: ["casual"], photo_url: SPECIMEN_ART.sneakers },
  ],
  listings: [
    {
      id: "demo-tee",
      title: "Vintage Y2K Pink Butterfly Baby Tee",
      price: 24.49,
      currency: "USD",
      image_url: SPECIMEN_ART.babyTee,
      url: null,
      seller: "Ragstock",
      condition: ["secondhand"],
      available: true,
      source: "shopify",
      size: "S",
      size_status: "match",
    },
  ],
  total_price: 24.49,
  budget_max: 50,
};

const settle = {
  hidden: { opacity: 0, y: 18 },
  show: { opacity: 1, y: 0 },
};

export default function StudioSpecimen() {
  const tee = SPECIMEN.listings[0];
  const jeans = SPECIMEN.closet_items[0];
  const sneakers = SPECIMEN.closet_items[1];

  return (
    <article className="sheet relative overflow-hidden">
      <header className="grid gap-6 border-b border-ink px-5 py-6 sm:px-8 sm:py-8 lg:grid-cols-[1.4fr_0.8fr] lg:items-end">
        <div>
          <p className="label text-oxblood" style={{ fontSize: "1.15rem" }}>Look book · a worked example</p>
          <h3 className="mt-2 font-display text-[clamp(2.4rem,5vw,4.25rem)] font-black italic leading-[0.92]">
            The jeans were already perfect.
          </h3>
        </div>
        <p className="font-serif text-[1.12rem] leading-relaxed text-ink-soft lg:pb-1">{SPECIMEN.why}</p>
      </header>

      <div className="grid lg:grid-cols-[1.35fr_0.9fr]">
        <div className="relative border-b border-ink px-5 py-8 sm:px-8 lg:border-b-0 lg:border-r">
          <div
            className="pointer-events-none absolute inset-0 opacity-[0.35]"
            style={{
              backgroundImage:
                "linear-gradient(#1b171210 1px, transparent 1px), linear-gradient(90deg, #1b171210 1px, transparent 1px)",
              backgroundSize: "32px 32px",
            }}
            aria-hidden
          />
          <p className="label relative text-denim">Pinned to the table</p>
          <p className="relative mt-2 max-w-sm font-serif italic text-ink-soft">
            Two pieces already hanging up. One find, set below them, is the only thing the budget spends.
          </p>

          <div className="relative mt-6 grid grid-cols-2 items-start gap-4 px-2 pt-4 sm:gap-6">
            <motion.div
              variants={settle}
              initial="hidden"
              whileInView="show"
              viewport={{ once: true, margin: "-40px" }}
              transition={{ duration: 0.55, ease: [0.2, 0.7, 0.2, 1] }}
            >
              <Polaroid item={jeans} tilt={-1.5} />
            </motion.div>
            <motion.div
              className="mt-8 sm:mt-12"
              variants={settle}
              initial="hidden"
              whileInView="show"
              viewport={{ once: true, margin: "-40px" }}
              transition={{ duration: 0.55, delay: 0.12, ease: [0.2, 0.7, 0.2, 1] }}
            >
              <Polaroid item={sneakers} tilt={1.5} />
            </motion.div>
            <motion.figure
              className="group relative col-span-2 mx-auto w-full max-w-[280px] bg-receipt p-2.5 pb-4 paper-shadow"
              variants={{
                hidden: { opacity: 0, y: 18, rotate: -1 },
                show: { opacity: 1, y: 0, rotate: -1 },
              }}
              initial="hidden"
              whileInView="show"
              viewport={{ once: true, margin: "-40px" }}
              transition={{ duration: 0.6, delay: 0.22, ease: [0.2, 0.7, 0.2, 1] }}
            >
              <span
                className="absolute -top-3 left-8 z-10 h-5 w-14 -rotate-3 bg-mustard/80"
                aria-hidden
              />
              <span className="absolute left-1/2 top-0 z-10 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-ink bg-mustard" aria-hidden />
              <div className="relative aspect-[4/5] overflow-hidden bg-[#efe1c6]">
                <img src={tee.image_url!} alt={tee.title} className="sepia-photo h-full w-full object-cover" />
                <span className="label absolute left-2 top-2 bg-ink px-1.5 py-0.5 text-[0.55rem] text-paper">secondhand</span>
              </div>
              <figcaption className="mt-3 px-1">
                <p className="label text-[0.58rem] text-ink-soft">{tee.seller}</p>
                <p className="font-display text-xl leading-snug">{tee.title}</p>
                <div className="mt-2 flex items-center justify-between gap-2">
                  <span className="font-mono text-lg font-bold">{money(tee.price)}</span>
                  <span className="label border border-sage px-1.5 py-0.5 text-[0.55rem] text-sage">Size {tee.size} ✓</span>
                </div>
              </figcaption>
              <span className="label absolute -right-2 -top-1 rotate-6 border-2 border-oxblood bg-receipt px-1.5 py-0.5 text-[0.52rem] text-oxblood">
                The only buy
              </span>
            </motion.figure>
          </div>
          <p className="relative mt-4 font-mono text-[0.68rem] text-ink-soft">
            Illustrations stand in for photos. In the Studio, these are yours and the shop’s.
          </p>
        </div>

        <aside className="bg-paper-deep/50 px-5 py-8 sm:px-8">
          <p className="label text-oxblood">The receipt</p>
          <p className="mt-2 font-serif leading-relaxed text-ink-soft">One buy, $24.49. Your jeans and sneakers cost nothing. Change from fifty: $25.51.</p>
          <div className="mt-6 flex flex-row items-end justify-center gap-4 sm:justify-start">
            <Receipt outfit={SPECIMEN} number={1} />
            <BudgetGlass total={SPECIMEN.total_price} budget={SPECIMEN.budget_max} />
          </div>
        </aside>
      </div>
    </article>
  );
}
