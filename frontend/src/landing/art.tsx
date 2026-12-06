const INK = "#1b1712";
const OX = "#8b2420";
const PAPER = "#f1e8d6";

export function Storefront({ className = "" }: { className?: string }) {
  const stripes = Array.from({ length: 12 }, (_, i) => i);
  return (
    <svg viewBox="0 0 420 300" className={className} fill="none" stroke={INK} strokeWidth="1.6" strokeLinejoin="round" strokeLinecap="round" role="img" aria-label="Line drawing of the House of Panache boutique storefront">
      {/* clouds */}
      <path d="M60 34 c6-10 22-10 26 0 c8-4 18 2 14 10 h-46 c-6-2-2-10 6-10z" />
      <path d="M318 24 c5-8 18-8 21 0 c7-3 14 2 11 8 h-38 c-5-2-1-8 6-8z" />
      {/* building */}
      <path d="M90 60 H330 V270 H90 Z" fill={PAPER} />
      <path d="M84 60 H336 M84 54 H336 V60 M84 54 V60" />
      <path d="M200 30 h20 v24 h-20z M196 30 h28" />
      {/* upper windows with shutters */}
      {[120, 190, 260].map((x) => (
        <g key={x}>
          <rect x={x} y={76} width={40} height={46} />
          <path d={`M${x + 20} 76 V122 M${x} 99 H${x + 40}`} />
          <path d={`M${x - 12} 74 h12 v50 h-12z M${x + 40} 74 h12 v50 h-12z`} />
          <path d={`M${x - 9} 82 h6 M${x - 9} 90 h6 M${x - 9} 98 h6 M${x - 9} 106 h6 M${x - 9} 114 h6 M${x + 43} 82 h6 M${x + 43} 90 h6 M${x + 43} 98 h6 M${x + 43} 106 h6 M${x + 43} 114 h6`} strokeWidth="1" />
          <path d={`M${x - 4} 124 h48 v8 h-48z`} />
          {[0, 1, 2, 3].map((k) => (
            <circle key={k} cx={x + 4 + k * 11} cy={122} r={3} fill={k % 2 ? OX : PAPER} />
          ))}
        </g>
      ))}
      {/* washing line with a tiny dress */}
      <path d="M168 138 Q210 148 252 138" strokeWidth="1" />
      <path d="M196 142 l4 -2 l4 2 l3 12 h-14z" fill={OX} />
      <path d="M220 143 h10 l2 8 h-14z" fill={PAPER} />
      {/* sign */}
      <rect x="140" y="158" width="140" height="22" fill={PAPER} />
      <text x="210" y="173" textAnchor="middle" fontFamily="Oswald, sans-serif" fontSize="11" letterSpacing="3" fill={INK} stroke="none">
        HOUSE · OF · PANACHE
      </text>
      {/* awning */}
      <path d="M96 186 H324 L334 210 H86 Z" fill={PAPER} />
      {stripes.map((i) => (
        <path key={i} d={`M${96 + i * 19} 186 h9.5 l${i < 6 ? -1 : 1} 24 h-10z`} fill={OX} stroke="none" opacity={0.85} />
      ))}
      <path d="M86 210 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0 q6 8 12 0" />
      {/* shop window with a clothes rack */}
      <rect x="104" y="220" width="120" height="50" fill="#fbf8f1" />
      <path d="M112 230 H216" />
      {[118, 136, 154, 172, 190].map((x, i) => (
        <g key={x}>
          <path d={`M${x + 6} 230 q0 -3 3 -3`} strokeWidth="1" />
          {i % 2 ? (
            <path d={`M${x} 234 l6 -3 l6 3 l2 6 l-3 1 v18 h-10 v-18 l-3 -1z`} fill={i === 3 ? OX : PAPER} />
          ) : (
            <path d={`M${x + 2} 234 h8 l4 26 h-16z`} fill={i === 2 ? "#c8963e" : PAPER} />
          )}
        </g>
      ))}
      {/* door */}
      <path d="M246 270 V226 q22 -14 44 0 V270" fill="#fbf8f1" />
      <path d="M268 270 V216" strokeWidth="1" />
      <circle cx="262" cy="248" r="1.6" fill={INK} />
      <text x="268" y="238" textAnchor="middle" fontFamily="Courier Prime, monospace" fontSize="6" fill={INK} stroke="none">OPEN</text>
      {/* figure with shopping bag */}
      <circle cx="306" cy="228" r="5" fill={PAPER} />
      <path d="M300 236 h12 l3 18 h-18z" fill={INK} />
      <path d="M302 254 v14 M310 254 v14" />
      <path d="M316 244 h8 v9 h-8z M318 244 q2 -5 4 0" fill={PAPER} />
      {/* lamp post and bicycle */}
      <path d="M58 270 V160 M50 160 h16 l-3 -14 h-10z" />
      <circle cx="58" cy="152" r="3" fill="#c8963e" />
      <circle cx="40" cy="258" r="12" />
      <circle cx="74" cy="258" r="12" />
      <path d="M40 258 L54 240 L74 258 M54 240 H66 L74 258 M50 236 h8 M66 240 l2 -8 h6" />
      {/* street */}
      <path d="M20 270 H400" strokeWidth="2" />
      <path d="M30 280 h30 M90 280 h50 M180 280 h20 M240 280 h60 M340 280 h40" strokeWidth="1" />
      <text x="384" y="292" fontFamily="EB Garamond, serif" fontStyle="italic" fontSize="9" fill={INK} stroke="none">
        H. o. P.
      </text>
    </svg>
  );
}

/** Mustard-to-oxblood painted band with a rack of clothes, for the specimen chat (after Wayfern). */
export function RackBand({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 1000 340" preserveAspectRatio="xMidYMid slice" className={className} aria-hidden>
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#e9c98a" />
          <stop offset="0.55" stopColor="#d49a58" />
          <stop offset="1" stopColor="#9c4a2e" />
        </linearGradient>
        <filter id="paint">
          <feTurbulence type="fractalNoise" baseFrequency="0.012 0.06" numOctaves="3" seed="4" />
          <feDisplacementMap in="SourceGraphic" scale="18" />
        </filter>
      </defs>
      <rect width="1000" height="340" fill="url(#sky)" />
      <g filter="url(#paint)" opacity="0.9">
        <path d="M0 230 Q120 170 240 210 T480 200 T720 190 T1000 205 V340 H0 Z" fill="#b8683a" />
        <path d="M0 270 Q160 230 320 262 T640 250 T1000 258 V340 H0 Z" fill="#8b3f28" />
        <path d="M0 305 Q200 285 420 300 T1000 296 V340 H0 Z" fill="#5e2a1e" />
      </g>
      <g stroke="#1b1712" strokeWidth="3" fill="none" opacity="0.75">
        <path d="M120 120 H880 M140 120 V330 M860 120 V330" />
        {Array.from({ length: 14 }, (_, i) => 175 + i * 50).map((x, i) => (
          <g key={x}>
            <path d={`M${x} 120 q0 -10 8 -10`} strokeWidth="2" />
            <path
              d={
                i % 3 === 0
                  ? `M${x - 18} 134 l18 -8 l18 8 l6 18 l-8 2 v70 h-32 v-70 l-8 -2z`
                  : i % 3 === 1
                    ? `M${x - 10} 132 h20 l12 92 h-44z`
                    : `M${x - 20} 132 l20 -6 l20 6 l4 110 h-48z`
              }
              fill={["#efe4c8", "#3e5a73", "#8b2420", "#c8963e", "#efe4c8", "#1b1712", "#7d8a6a"][i % 7]}
              fillOpacity="0.55"
            />
          </g>
        ))}
      </g>
    </svg>
  );
}

function svgUrl(svg: string) {
  return "data:image/svg+xml;utf8," + encodeURIComponent(svg);
}

const frame = (inner: string, bg: string) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 250"><rect width="200" height="250" fill="${bg}"/><g fill="none" stroke="#1b1712" stroke-width="3" stroke-linejoin="round" stroke-linecap="round">${inner}</g></svg>`;

export const SPECIMEN_ART = {
  babyTee: svgUrl(
    frame(
      `<path d="M70 60 L48 72 L34 100 L54 110 L62 96 L62 190 L138 190 L138 96 L146 110 L166 100 L152 72 L130 60 C126 74 112 80 100 80 C88 80 74 74 70 60 Z" fill="#e3a3b5"/><path d="M80 130 q20 -14 40 0 q-20 14 -40 0z" fill="#f7f3ea"/><path d="M92 124 l-8 -8 M108 124 l8 -8" stroke-width="2"/><path d="M62 180 H138" stroke-width="2"/>`,
      "#efe1c6",
    ),
  ),
  jeans: svgUrl(
    frame(
      `<path d="M62 40 H138 L146 220 H110 L100 100 L90 220 H54 Z" fill="#6f8eaa"/><path d="M62 54 H138 M100 54 V96 M74 66 q10 10 20 0 M106 66 q10 10 20 0" stroke-width="2"/><path d="M54 200 q-6 14 -10 20 H96 L92 200 M146 200 q6 14 10 20 H104 L108 200" fill="#6f8eaa"/>`,
      "#e8dcc2",
    ),
  ),
  sneakers: svgUrl(
    frame(
      `<path d="M30 160 V120 H72 C82 136 104 142 130 146 L168 154 C178 156 178 176 168 176 H30 Z" fill="#fbf8f1"/><path d="M30 168 H172" /><path d="M76 132 l10 -6 M86 138 l10 -6 M96 142 l10 -6" stroke-width="2"/><path d="M110 150 q20 -10 40 4" stroke="#8b2420" stroke-width="5"/>`,
      "#e6d9bf",
    ),
  ),
};
