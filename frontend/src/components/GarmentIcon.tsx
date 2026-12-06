const PATHS: Record<string, string> = {
  top: "M22 10 L14 14 L6 24 L13 30 L18 25 L18 54 L46 54 L46 25 L51 30 L58 24 L50 14 L42 10 C40 15 36 17 32 17 C28 17 24 15 22 10 Z",
  bottom: "M18 8 L46 8 L48 56 L36 56 L32 24 L28 56 L16 56 Z M18 14 L46 14",
  dress: "M24 6 L28 6 L30 14 L34 14 L36 6 L40 6 L40 18 L36 26 L50 58 L14 58 L28 26 L24 18 Z",
  outerwear: "M22 8 L32 20 L42 8 L54 16 L58 46 L50 48 L48 30 L48 58 L16 58 L16 30 L14 48 L6 46 L10 16 Z M32 20 L32 58",
  shoes: "M8 40 L8 26 L20 26 C24 32 30 34 38 36 L54 40 C58 41 58 48 54 48 L8 48 Z M8 44 L56 44",
  bag: "M12 24 L52 24 L48 56 L16 56 Z M22 24 C22 12 42 12 42 24",
  accessory: "M32 10 C44 10 52 18 52 30 C52 44 44 52 32 52 C20 52 12 44 12 30 C12 18 20 10 32 10 Z M22 30 L42 30",
};

export default function GarmentIcon({ category, className = "" }: { category?: string; className?: string }) {
  const d = PATHS[category || ""] || PATHS.top;
  return (
    <svg viewBox="0 0 64 64" className={className} fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden>
      <path d={d} />
    </svg>
  );
}
