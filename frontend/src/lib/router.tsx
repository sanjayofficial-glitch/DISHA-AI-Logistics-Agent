/**
 * Minimal hash router — no dependency, no bundle cost.
 *
 * Hash routing is deliberate: the app is served as a static SPA, so hash URLs
 * deep-link, survive refresh and work behind any static host without server
 * rewrites. Back/forward buttons work because we listen to `hashchange`.
 *
 * Route grammar:  #/<screen>[/<id>][?query]
 *   #/assistant
 *   #/assistant/thr-abc123
 *   #/activity?thread=thr-abc123
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useState, ReactNode } from "react";

export interface Route {
  /** First path segment, "" when at root. */
  screen: string;
  /** Remaining path segments. */
  params: string[];
  /** Parsed query string. */
  query: Record<string, string>;
  /** Raw hash without leading "#". */
  raw: string;
}

function parse(hash: string): Route {
  const raw = hash.replace(/^#\/?/, "");
  const [pathPart, queryPart] = raw.split("?");
  const segments = pathPart.split("/").filter(Boolean);
  const query: Record<string, string> = {};
  if (queryPart) {
    for (const pair of queryPart.split("&")) {
      const [k, v] = pair.split("=");
      if (k) query[decodeURIComponent(k)] = decodeURIComponent(v ?? "");
    }
  }
  return { screen: segments[0] ?? "", params: segments.slice(1), query, raw };
}

interface RouterCtx extends Route {
  navigate: (path: string, opts?: { replace?: boolean }) => void;
}

const Ctx = createContext<RouterCtx | null>(null);

export function navigate(path: string, opts: { replace?: boolean } = {}) {
  const target = path.startsWith("#") ? path : `#/${path.replace(/^\/+/, "")}`;
  if (window.location.hash === target) return;
  if (opts.replace) {
    window.history.replaceState(null, "", target);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  } else {
    window.location.hash = target;
  }
}

export function RouterProvider({ children }: { children: ReactNode }) {
  const [route, setRoute] = useState<Route>(() => parse(window.location.hash));

  useEffect(() => {
    const onChange = () => setRoute(parse(window.location.hash));
    window.addEventListener("hashchange", onChange);
    // Normalise an empty hash so the address bar always shows a real screen.
    if (!window.location.hash) {
      window.history.replaceState(null, "", "#/assistant");
      setRoute(parse("#/assistant"));
    }
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  const nav = useCallback((path: string, opts?: { replace?: boolean }) => navigate(path, opts), []);

  const value = useMemo<RouterCtx>(() => ({ ...route, navigate: nav }), [route, nav]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useRoute(): RouterCtx {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useRoute must be used inside RouterProvider");
  return ctx;
}

/** Anchor that participates in hash routing without a full page load. */
export function Link({
  to,
  children,
  className,
  onClick,
  ...rest
}: {
  to: string;
  children: ReactNode;
  className?: string;
  onClick?: () => void;
} & Omit<React.AnchorHTMLAttributes<HTMLAnchorElement>, "href" | "onClick">) {
  return (
    <a
      href={to.startsWith("#") ? to : `#/${to.replace(/^\/+/, "")}`}
      className={className}
      onClick={(e) => {
        onClick?.();
        // Let modified clicks (new tab) behave natively.
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
        e.preventDefault();
        navigate(to);
      }}
      {...rest}
    >
      {children}
    </a>
  );
}
