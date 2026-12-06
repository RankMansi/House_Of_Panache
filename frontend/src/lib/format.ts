export const money = (n: number | null | undefined) => (typeof n === "number" ? `$${n.toFixed(2)}` : "");

const SWATCHES: Record<string, string> = {
  black: "#1b1712", white: "#f7f3ea", cream: "#efe4c8", ivory: "#f3ecd9", beige: "#d9c7a3", tan: "#c19a6b",
  camel: "#b98a52", brown: "#6b4a2f", chocolate: "#4a2f1d", khaki: "#a89a6a", olive: "#6b6b3a", sage: "#7d8a6a",
  green: "#4f7350", forest: "#2f4a33", mint: "#a8d5b5", teal: "#2f6f6f", blue: "#3e5a73", denim: "#4a6a8a",
  navy: "#1f2d4a", "light blue": "#9fbcd6", "sky blue": "#8ec1e6", red: "#a3201c", burgundy: "#6b1f2a",
  oxblood: "#8b2420", maroon: "#6a1f24", pink: "#e3a3b5", "hot pink": "#d94680", blush: "#e8c1c0", rose: "#c97c86",
  purple: "#6b4a8a", lavender: "#b9a6d6", lilac: "#c6a8d4", yellow: "#e8c547", mustard: "#c8963e", gold: "#c9a24a",
  orange: "#d9772b", rust: "#a4502a", coral: "#e7836d", grey: "#8a8580", gray: "#8a8580", charcoal: "#3b3835",
  silver: "#b8b6b0", multicolor: "conic-gradient(#a3201c,#c8963e,#4f7350,#3e5a73,#6b4a8a,#a3201c)",
};

export function swatch(color: string): string | null {
  const c = color.toLowerCase().trim();
  if (SWATCHES[c]) return SWATCHES[c];
  const word = Object.keys(SWATCHES).find((k) => c.split(/\s+/).includes(k));
  return word ? SWATCHES[word] : null;
}

export function issueNumber() {
  const start = new Date("2026-01-01").getTime();
  return String(Math.max(1, Math.floor((Date.now() - start) / 86_400_000))).padStart(3, "0");
}

export function longDate(d = new Date()) {
  return d.toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", year: "numeric" });
}
