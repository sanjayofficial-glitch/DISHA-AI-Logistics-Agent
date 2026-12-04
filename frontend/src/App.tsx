import { useEffect, useState } from "react";
import { clearSession, getToken, getUser, saveSession, DemoUser } from "./lib/api";
import { LoginPage } from "./pages/Auth";
import { AppShell } from "./ui/shell/Shell";
import { AuthUserProvider } from "./components/authContext";
import { RouterProvider, useRoute } from "./lib/router";
import { ToastProvider } from "./ui/Toast";
import { ScreenRouter } from "./pages/ScreenRouter";

function Booting() {
  return (
    <div className="flex min-h-dvh items-center justify-center bg-brand-warm">
      <div className="flex flex-col items-center gap-3" role="status" aria-live="polite">
        <div className="flex gap-1.5">
          {[0, 1, 2].map((i) => (
            <span
              key={i}
              className="h-2 w-2 animate-live-pulse rounded-full bg-or-500"
              style={{ animationDelay: `${i * 200}ms` }}
            />
          ))}
        </div>
        <span className="text-caption font-medium text-ink-3">Starting DISHA…</span>
      </div>
    </div>
  );
}

function Authenticated({ user, onLogout }: { user: DemoUser; onLogout: () => void }) {
  const route = useRoute();
  return (
    <AppShell user={user} onLogout={onLogout}>
      <ScreenRouter screen={route.screen} params={route.params} query={route.query} />
    </AppShell>
  );
}

export default function App() {
  const [user, setUser] = useState<DemoUser | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const token = getToken();
    const stored = getUser();
    if (token && stored) setUser(stored);
    setReady(true);

    // A 401 anywhere clears the session; reflect that in the UI.
    const onStorage = () => {
      if (!getToken()) setUser(null);
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  if (!ready) return <Booting />;

  return (
    <RouterProvider>
      <ToastProvider>
        {!user ? (
          <LoginPage
            onLogin={(token, u) => {
              saveSession(token, u);
              setUser(u);
            }}
          />
        ) : (
          <AuthUserProvider value={user}>
            <Authenticated
              user={user}
              onLogout={() => {
                clearSession();
                setUser(null);
                window.location.hash = "#/assistant";
              }}
            />
          </AuthUserProvider>
        )}
      </ToastProvider>
    </RouterProvider>
  );
}
