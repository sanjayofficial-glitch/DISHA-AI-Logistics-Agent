import { cn } from "../../lib/utils";

/**
 * IndiaCorridorMap — static, zero-API, self-contained SVG of India's
 * freight corridor network. Stylized, not to scale. Highlights the East
 * India hubs DISHA matches on; animated dashed route lines and pulsing
 * milestone pins. No maps API, no network calls, fully offline.
 */

interface Hub {
  name: string;
  x: number;
  y: number;
  major?: boolean;
}

const HUBS: Hub[] = [
  { name: "Delhi", x: 128, y: 98, major: true },
  { name: "Mumbai", x: 96, y: 282, major: true },
  { name: "Kolkata", x: 214, y: 252, major: true },
  { name: "Rourkela", x: 188, y: 298, major: true },
  { name: "Sambalpur", x: 178, y: 290 },
  { name: "Jharsuguda", x: 172, y: 280 },
  { name: "Raipur", x: 156, y: 308 },
  { name: "Angul", x: 183, y: 294 },
  { name: "Cuttack", x: 190, y: 302 },
  { name: "Paradip", x: 196, y: 310 },
];

const ROUTES: string[] = [
  "M188 298 L190 302 L196 310", // Rourkela → Cuttack → Paradip
  "M172 280 L188 298 L178 290 L183 294 L190 302", // Jharsuguda → Rourkela → Sambalpur → Angul → Cuttack
  "M214 252 L188 298", // Kolkata → Rourkela
  "M156 308 L172 280", // Raipur → Jharsuguda
  "M128 98 L214 252", // Delhi → Kolkata
  "M96 282 L128 98", // Mumbai → Delhi
  "M96 282 L156 308", // Mumbai → Raipur
];

const INDIA_OUTLINE =
  "M150 16 L198 24 L222 36 L250 44 L282 62 L290 90 L272 112 L254 128 L240 154 " +
  "L248 178 L244 204 L232 226 L246 250 L272 264 L290 288 L280 314 L254 320 " +
  "L232 302 L214 290 L198 298 L184 308 L172 324 L156 332 L148 354 L138 374 " +
  "L128 394 L126 416 L136 436 L146 450 L158 444 L168 426 L176 406 L186 390 " +
  "L192 368 L200 350 L206 334 L216 318 L224 298 L236 284 L228 260 L218 246 " +
  "L204 240 L190 226 L182 208 L176 186 L166 170 L156 158 L146 144 L142 126 " +
  "L134 108 L124 100 L114 120 L104 150 L94 180 L88 212 L86 240 L92 268 " +
  "L102 292 L112 322 L120 362 L128 394 L130 412 L136 432 L146 450 Z";

export function IndiaCorridorMap({
  className,
  route,
}: {
  className?: string;
  /** Highlight the corridor between two hubs (city names as typed). */
  route?: { origin: string; destination: string } | null;
}) {
  const normalize = (s: string) => s.trim().toLowerCase().replace(/[^a-z]/g, "");
  const originHub = route ? HUBS.find((h) => normalize(h.name) === normalize(route.origin)) : undefined;
  const destHub = route ? HUBS.find((h) => normalize(h.name) === normalize(route.destination)) : undefined;
  const activeRoute =
    originHub && destHub && originHub !== destHub
      ? `M${originHub.x} ${originHub.y} L${destHub.x} ${destHub.y}`
      : null;

  return (
    <svg
      viewBox="0 0 420 480"
      role="img"
      aria-label="Stylized map of India showing DISHA freight hubs and corridor routes"
      className={cn("w-full h-auto select-none", className)}
    >
      <defs>
        <linearGradient id="route-grad" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#f97316" stopOpacity="0.9" />
          <stop offset="100%" stopColor="#fbbf24" stopOpacity="0.55" />
        </linearGradient>
        <radialGradient id="hub-glow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#f97316" stopOpacity="0.5" />
          <stop offset="100%" stopColor="#f97316" stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* silhouette */}
      <path d={INDIA_OUTLINE} fill="#11182d" stroke="#18223d" strokeWidth="1.5" strokeLinejoin="round" />
      <path d={INDIA_OUTLINE} fill="none" stroke="url(#route-grad)" strokeWidth="1" opacity="0.25" />

      {/* animated corridor routes */}
      {ROUTES.map((d, i) => (
        <path
          key={i}
          d={d}
          fill="none"
          stroke="url(#route-grad)"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeDasharray="6 10"
          className="animate-dash"
        />
      ))}

      {/* active corridor highlight (origin → destination) */}
      {activeRoute && (
        <g>
          <path
            d={activeRoute}
            fill="none"
            stroke="url(#route-grad)"
            strokeWidth="3.2"
            strokeLinecap="round"
            strokeDasharray="10 8"
            className="animate-dash"
            opacity="0.95"
          />
          <circle cx={originHub!.x} cy={originHub!.y} r="7" fill="#34d399" opacity="0.5" className="animate-ping" style={{ transformOrigin: "center", transformBox: "fill-box" }} />
          <circle cx={originHub!.x} cy={originHub!.y} r="4.5" fill="#34d399" stroke="#060913" strokeWidth="1.2" />
          <circle cx={destHub!.x} cy={destHub!.y} r="5" fill="#f97316" stroke="#060913" strokeWidth="1.4" />
        </g>
      )}

      {/* hubs */}
      {HUBS.map((hub) => (
        <g key={hub.name}>
          <circle cx={hub.x} cy={hub.y} r="12" fill="url(#hub-glow)" />
          {hub.major && (
            <circle
              cx={hub.x}
              cy={hub.y}
              r="6"
              fill="#f97316"
              opacity="0.35"
              className="animate-ping"
              style={{ transformOrigin: "center", transformBox: "fill-box" }}
            />
          )}
          <circle cx={hub.x} cy={hub.y} r={hub.major ? 4.5 : 3.5} fill="#f97316" stroke="#060913" strokeWidth="1.2" />
          <text
            x={hub.x + 9}
            y={hub.y + 3}
            fontSize="9"
            fill="#cbd5e1"
            fontWeight={hub.major ? 600 : 400}
            letterSpacing="0.02em"
          >
            {hub.name}
          </text>
        </g>
      ))}

      {/* legend */}
      <g fontSize="8.5" fill="#64748b">
        <circle cx="18" cy="452" r="3" fill="#f97316" />
        <text x="26" y="455">Freight hub</text>
        <line x1="18" y1="466" x2="44" y2="466" stroke="#fbbf24" strokeWidth="1.5" strokeDasharray="4 5" />
        <text x="50" y="469">Active corridor</text>
        <text x="18" y="482" fill="#475569">Stylized · not to scale</text>
      </g>
    </svg>
  );
}
