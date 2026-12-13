import { useState } from "react";
import { isShopUrl, type Listing } from "../lib/api";
import { money } from "../lib/format";

export default function ListingCard({ listing, compact = false }: { listing: Listing; compact?: boolean }) {
  const [broken, setBroken] = useState(false);
  const sample = listing.source === "fallback_dataset";
  const sold = listing.available === false;
  const canShop = !sample && isShopUrl(listing.url);

  return (
    <article className="group relative flex flex-col bg-receipt paper-shadow transition-transform duration-200 hover:-translate-y-0.5">
      <div className={`relative overflow-hidden ${compact ? "aspect-square" : "aspect-[4/5]"} hatched`}>
        {listing.image_url && !broken ? (
          <img src={listing.image_url} alt={listing.title} loading="lazy" onError={() => setBroken(true)} className="sepia-photo h-full w-full object-cover" />
        ) : (
          <div className="flex h-full items-center justify-center p-4 text-center label text-ink-soft">No photograph on file</div>
        )}
        {sample && (
          <div className="absolute inset-0 flex items-center justify-center">
            <span className="stamp -rotate-12 bg-paper/80 text-oxblood text-sm">Sample</span>
          </div>
        )}
        {sold && (
          <div className="absolute inset-0 flex items-center justify-center bg-paper/40">
            <span className="stamp -rotate-[18deg] bg-paper/90 text-oxblood text-lg">Sold</span>
          </div>
        )}
        {listing.condition?.length ? (
          <div className="absolute left-2 top-2 flex flex-wrap gap-1">
            {listing.condition.map((c) => (
              <span key={c} className="label bg-ink px-1.5 py-0.5 text-[0.55rem] text-paper">
                {c}
              </span>
            ))}
          </div>
        ) : null}
      </div>
      <div className="flex flex-1 flex-col gap-1.5 p-3">
        <p className="label text-[0.6rem] text-ink-soft">{listing.seller || "Secondhand seller"}</p>
        <h4 className="font-display text-[1.02rem] leading-snug line-clamp-2">{listing.title}</h4>
        <div className="mt-auto flex flex-wrap items-center justify-between gap-x-2 gap-y-1 pt-1">
          <span className="font-mono text-lg font-bold">{money(listing.price)}</span>
          {listing.size_status === "match" && (
            <span className="label whitespace-nowrap border border-sage px-1.5 py-0.5 text-[0.55rem] text-sage">Size {listing.size || ""} ✓</span>
          )}
          {listing.size_status === "unverified" && (
            <span
              className="label whitespace-nowrap border border-mustard bg-mustard/10 px-1.5 py-0.5 text-[0.55rem] text-[#8a6320]"
              title={listing.size ? "Check the merchant's size details before buying"
                : "The catalog doesn't include this item's size. It's usually on the store's page"}
            >
              {listing.size ? `Size ${listing.size} · verify` : "Size: check store"}
            </span>
          )}
        </div>
        {canShop ? (
          <a
            href={listing.url!}
            target="_blank"
            rel="noopener noreferrer"
            className="label mt-1 flex items-center justify-between border-t border-ink pt-2 text-[0.62rem] hover:text-oxblood"
          >
            Visit the shop <span aria-hidden>↗</span>
          </a>
        ) : (
          <span className="label mt-1 border-t border-ink/30 pt-2 text-[0.62rem] text-ink-soft">
            {sample ? "Placeholder: not a real listing" : "No shop link"}
          </span>
        )}
      </div>
    </article>
  );
}
