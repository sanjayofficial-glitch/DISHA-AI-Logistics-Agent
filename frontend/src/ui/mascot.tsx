/**
 * DishaMascot — the original DISHA assistant character.
 *
 * Built only from the LoadSaathi brand geometry:
 *   orange block  = the unused-capacity block in the logo
 *   navy visor    = the ink of the wordmark
 *   blue dot      = the shipment-demand block / "intelligence online"
 *   two wheels    = the truck wheels in the logo
 *   speed dashes  = the efficiency lines
 *
 * Pure SVG, no raster assets, no external library. Every expression is a
 * different arrangement of the SAME shapes, so the character stays consistent
 * across all screens. Never used on operational tables — assistant surfaces only.
 */
import { CSSProperties } from "react";

export type MascotExpression =
  | "welcoming"
  | "thinking"
  | "searching"
  | "discovering"
  | "evaluating"
  | "waiting"
  | "success"
  | "warning"
  | "error";

type Size = "sm" | "md" | "lg" | "hero";

const PX: Record<Size, number> = { sm: 24, md: 40, lg: 72, hero: 160 };

const ORANGE = "#F15A24";
const NAVY = "#0D2340";
const BLUE = "#2E6FB5";
const WARM = "#FFF7E6";
const SLATE = "#94A3B8";

interface EyeProps {
  cx: number;
  cy: number;
  expression: MascotExpression;
}

function Eye({ cx, cy, expression }: EyeProps) {
  // Every eye is drawn inside the navy visor, so the "white" is warm white.
  const common = { fill: WARM };
  switch (expression) {
    case "thinking":
      // flat, focused lines
      return <rect x={cx - 4} y={cy - 1} width={8} height={2.6} rx={1.3} {...common} />;
    case "searching":
      // magnifier arcs
      return (
        <>
          <circle cx={cx} cy={cy} r={3.4} fill="none" stroke={WARM} strokeWidth={2.4} />
          <rect x={cx + 2} y={cy + 2} width={5} height={2.2} rx={1.1} fill={WARM} transform={`rotate(45 ${cx + 2} ${cy + 2})`} />
        </>
      );
    case "evaluating":
      // half-lids: a flat top with a small rounded bottom
      return (
        <>
          <rect x={cx - 4} y={cy - 3} width={8} height={3} rx={1.2} fill={NAVY} opacity={0.55} />
          <rect x={cx - 3.2} y={cy} width={6.4} height={3.2} rx={1.6} {...common} />
        </>
      );
    case "waiting":
      return <circle cx={cx} cy={cy} r={2.4} {...common} />;
    case "success":
      // upward happy arcs
      return <path d={`M ${cx - 4} ${cy + 1.5} q 4 -5 8 0`} fill="none" stroke={WARM} strokeWidth={2.4} strokeLinecap="round" />;
    case "warning":
      return <rect x={cx - 3} y={cy - 3} width={6} height={6} rx={1.6} {...common} />;
    case "error":
      // x marks
      return (
        <>
          <rect x={cx - 3.4} y={cy - 0.6} width={6.8} height={2.2} rx={1.1} fill={WARM} transform={`rotate(45 ${cx} ${cy})`} />
          <rect x={cx - 3.4} y={cy - 0.6} width={6.8} height={2.2} rx={1.1} fill={WARM} transform={`rotate(-45 ${cx} ${cy})`} />
        </>
      );
    case "discovering":
    case "welcoming":
    default:
      // soft friendly circles with a hint of pupil
      return (
        <>
          <circle cx={cx} cy={cy} r={3.4} {...common} />
          <circle cx={cx + 0.6} cy={cy + 0.4} r={1.25} fill={NAVY} />
        </>
      );
  }
}

export function DishaMascot({
  expression = "welcoming",
  size = "md",
  live = false,
  className = "",
  title,
}: {
  expression?: MascotExpression;
  size?: Size | number;
  /** Adds a slow bob + pulsing antenna dot — only while a task is running. */
  live?: boolean;
  className?: string;
  title?: string;
}) {
  const px = typeof size === "number" ? size : PX[size];
  const antennaOn = expression !== "error";
  const tilt = expression === "searching" ? -6 : expression === "thinking" ? -3 : 0;

  const style: CSSProperties = {
    width: px,
    height: px,
    transform: `rotate(${tilt}deg)`,
    transition: "transform 200ms cubic-bezier(.4,0,.2,1)",
  };

  const label =
    title ??
    `Disha, the DISHA assistant — ${expression}`;

  return (
    <span
      className={`inline-block shrink-0 ${live ? "animate-bob" : ""} ${className}`}
      style={style}
      role="img"
      aria-label={label}
    >
      <svg viewBox="0 0 64 64" width="100%" height="100%" fill="none" xmlns="http://www.w3.org/2000/svg">
        {/* speed dashes = efficiency */}
        <g stroke={BLUE} strokeWidth={2.4} strokeLinecap="round" opacity={0.85}>
          <path d="M55 20 h5" />
          <path d="M56.5 25 h3.5" />
          <path d="M55 30 h5" />
        </g>

        {/* antenna = intelligence online */}
        <path d="M32 12 v6" stroke={NAVY} strokeWidth={2.6} strokeLinecap="round" />
        <circle
          cx={32}
          cy={9}
          r={3.2}
          fill={antennaOn ? BLUE : SLATE}
          className={live && antennaOn ? "animate-live-pulse" : undefined}
        />

        {/* head = the orange capacity block */}
        <rect x={12} y={18} width={34} height={28} rx={10} fill={ORANGE} />
        {/* visor = navy ink */}
        <rect x={17} y={24} width={24} height={13} rx={5.5} fill={NAVY} />

        {/* eyes */}
        <Eye cx={24.5} cy={30.5} expression={expression} />
        <Eye cx={33.5} cy={30.5} expression={expression} />

        {/* mouth cue (kept minimal so it never becomes cartoonish) */}
        {expression === "success" && (
          <path d="M27 38.5 q5 3.5 10 0" stroke={WARM} strokeWidth={1.8} strokeLinecap="round" />
        )}
        {expression === "welcoming" && (
          <path d="M29 38.5 q3 1.8 6 0" stroke={WARM} strokeWidth={1.6} strokeLinecap="round" opacity={0.85} />
        )}

        {/* body = the truck trapezoid */}
        <path d="M22 46 h14 l3 8 h-20 z" fill={NAVY} />
        {/* wheels = reliable transportation */}
        <circle cx={22.5} cy={55} r={2.6} fill={BLUE} />
        <circle cx={36.5} cy={55} r={2.6} fill={BLUE} />

        {/* discovering sparkle */}
        {expression === "discovering" && (
          <path
            d="M50 12 l1.3 3.2 3.2 1.3 -3.2 1.3 -1.3 3.2 -1.3 -3.2 -3.2 -1.3 3.2 -1.3 z"
            fill={BLUE}
            opacity={0.9}
          />
        )}

        {/* warning: amber dot on the antenna */}
        {expression === "warning" && <circle cx={32} cy={9} r={3.2} fill="#B7791F" />}
      </svg>
    </span>
  );
}

/** Wordmark: original SVG mark + DISHA + LoadSaathi endorsement. */
export function DishaLogo({
  size = 36,
  showWordmark = true,
  subtitle = "LoadSaathi",
  className = "",
}: {
  size?: number;
  showWordmark?: boolean;
  subtitle?: string | null;
  className?: string;
}) {
  return (
    <span className={`inline-flex items-center gap-2.5 ${className}`}>
      <svg
        width={size}
        height={size}
        viewBox="0 0 48 48"
        role="img"
        aria-label="DISHA logo"
        className="shrink-0"
      >
        <rect x="2" y="2" width="44" height="44" rx="12" fill={NAVY} />
        {/* orange block = unused capacity */}
        <rect x="10" y="12" width="13" height="13" rx="3.5" fill={ORANGE} />
        {/* blue block = shipment demand */}
        <rect x="25" y="12" width="13" height="13" rx="3.5" fill={BLUE} />
        {/* puzzle connection */}
        <path d="M23 18.5 h2" stroke={WARM} strokeWidth={2.4} strokeLinecap="round" />
        {/* truck + wheels = movement */}
        <path d="M13 31 h14 l2.5 6 h-19 z" fill={WARM} />
        <circle cx="13.5" cy="39" r="2.2" fill={ORANGE} />
        <circle cx="28.5" cy="39" r="2.2" fill={BLUE} />
        {/* speed lines = efficiency */}
        <path d="M33 30 h5 M34.5 34 h3.5" stroke={WARM} strokeWidth={1.8} strokeLinecap="round" opacity={0.7} />
      </svg>
      {showWordmark && (
        <span className="leading-none">
          <span className="block font-display text-[1.05rem] font-extrabold tracking-tight text-ink">
            DISHA
          </span>
          {subtitle && (
            <span className="mt-0.5 block text-[0.625rem] font-semibold uppercase tracking-[0.14em] text-ink-3">
              {subtitle}
            </span>
          )}
        </span>
      )}
    </span>
  );
}
