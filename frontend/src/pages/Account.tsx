/**
 * Profile, preferences, security, help (brief screens 46–51).
 *
 * Only what the backend supports is editable. Everything else is a labelled
 * read-only or not-supported row — no dead inputs.
 */
import { useCallback, useEffect, useState } from "react";
import { addFact, API_URL, deleteFact, Fact, listFacts } from "../lib/api";
import { useAuthUser } from "../components/authContext";
import {
  Avatar,
  Badge,
  Button,
  Card,
  CardHeader,
  CapabilityBadge,
  Field,
  Input,
  PageHeader,
} from "../ui/primitives";
import { EmptyState, ErrorState, LoadingState, Sheet } from "../ui/feedback";
import { useToast } from "../ui/Toast";
import { CAPABILITIES, CAPABILITY_GROUPS } from "../lib/capabilities";
import { Link } from "../lib/router";
import { relative } from "../lib/format";
import {
  Brain,
  Info,
  Languages,
  Lock,
  LogOut,
  ShieldCheck,
  Sparkles,
  Trash2,
  User,
} from "lucide-react";

export function getLanguage(): string {
  return localStorage.getItem("disha_lang") ?? "en";
}
export function setLanguage(lang: string) {
  localStorage.setItem("disha_lang", lang);
}

export function AccountPage({ view }: { view?: string }) {
  if (view === "help") return <HelpPage />;
  return <ProfilePage />;
}

/* ========================================================================== */
/* Profile                                                                    */
/* ========================================================================== */

function ProfilePage() {
  const user = useAuthUser();
  const [facts, setFacts] = useState<Fact[] | null>(null);
  const [lang, setLangState] = useState(getLanguage());
  const [error, setError] = useState<string | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [newFact, setNewFact] = useState("");
  const [busy, setBusy] = useState(false);
  const toast = useToast();

  const load = useCallback(async () => {
    try {
      setFacts(await listFacts());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load your memory.");
      setFacts([]);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function saveFact() {
    const text = newFact.trim();
    if (!text) return;
    setBusy(true);
    try {
      await addFact(text);
      setNewFact("");
      setShowAdd(false);
      await load();
      toast.push("Saved to DISHA's memory.", "success");
    } catch (e) {
      toast.push(`Could not save: ${e instanceof Error ? e.message : "unknown"}`, "error");
    } finally {
      setBusy(false);
    }
  }

  async function removeFact(id: string) {
    try {
      await deleteFact(id);
      await load();
      toast.push("Fact deleted.", "info");
    } catch (e) {
      toast.push(`Could not delete: ${e instanceof Error ? e.message : "unknown"}`, "error");
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Account"
        title="Profile & settings"
        subtitle="Your identity in this demo build, your assistant preferences and everything DISHA remembers about you."
      />

      <div className="grid gap-4 lg:grid-cols-2">
        {/* ---- identity ---- */}
        <Card className="p-4">
          <CardHeader title="Account" subtitle="From the verified JWT claims" icon={<User size={16} />} />
          <div className="mt-3 flex items-center gap-3">
            <Avatar name={user.display_name} size={52} />
            <div className="min-w-0">
              <div className="truncate text-h3 font-semibold text-ink">{user.display_name}</div>
              <div className="font-mono text-caption text-ink-3">{user.user_id}</div>
            </div>
            <Badge tone="neutral" className="ml-auto">
              {user.role}
            </Badge>
          </div>
          <dl className="mt-3 divide-y divide-line">
            <Row label="Display name" value={user.display_name} />
            <Row label="Role" value={user.role} />
            <Row label="User id" value={user.user_id} mono />
            <Row label="API path" value={`${API_URL} (proxied)`} mono />
            <Row label="Token lifetime" value="60 minutes (dev JWT)" />
          </dl>
          <div className="mt-3 rounded-md border border-line bg-surface-inset p-2.5">
            <div className="flex items-center gap-1.5">
              <CapabilityBadge state="not_built" label="Editing not available" />
            </div>
            <p className="mt-1 text-caption text-ink-3">
              There is no profile write endpoint, so name and role cannot be edited here. That is a
              backend gap, not a hidden feature.
            </p>
          </div>
        </Card>

        {/* ---- preferences ---- */}
        <Card className="p-4">
          <CardHeader title="Preferences" subtitle="Stored in this browser" icon={<Languages size={16} />} />
          <div className="mt-3 space-y-3">
            <Field label="Assistant language" htmlFor="lang" hint="Changes the composer placeholder. DISHA already understands Hindi and Hinglish in the backend.">
              <select
                id="lang"
                value={lang}
                onChange={(e) => {
                  setLangState(e.target.value);
                  setLanguage(e.target.value);
                  toast.push("Language preference saved.", "success");
                }}
                className="h-11 w-full rounded-md border border-line-strong bg-surface px-3 text-body-sm text-ink focus:outline-none focus:ring-2 focus:ring-bl-500"
              >
                <option value="en">English</option>
                <option value="hi">हिंदी (Hindi)</option>
                <option value="hinglish">Hinglish</option>
              </select>
            </Field>

            <div className="rounded-md border border-line bg-surface-inset p-2.5">
              <div className="flex items-center gap-2">
                <span className="text-body-sm font-medium text-ink">Spoken replies</span>
                <CapabilityBadge state="live" />
              </div>
              <p className="mt-0.5 text-caption text-ink-3">
                Toggle mute inside the assistant. Speech uses your browser's speech synthesis — audio
                never leaves the device.
              </p>
            </div>

            <div className="rounded-md border border-line p-2.5">
              <div className="flex items-center gap-2">
                <span className="text-body-sm font-medium text-ink">Notification preferences</span>
                <CapabilityBadge state="not_built" />
              </div>
              <p className="mt-0.5 text-caption text-ink-3">
                Notifications are read-only in this build; there is no preferences model.
              </p>
            </div>
          </div>
        </Card>

        {/* ---- memory ---- */}
        <Card className="p-4">
          <CardHeader
            title="What DISHA remembers"
            subtitle="Only facts you explicitly asked it to keep."
            icon={<Brain size={16} />}
            actions={
              <Button size="sm" variant="secondary" onClick={() => setShowAdd(true)}>
                Add fact
              </Button>
            }
          />
          {error ? (
            <ErrorState title="Could not load memory" detail={error} onRetry={load} />
          ) : facts === null ? (
            <LoadingState label="Loading memory…" rows={2} />
          ) : facts.length === 0 ? (
            <EmptyState
              title="Nothing stored yet"
              hint='Ask DISHA to "remember that …" or add a fact here. You can delete any fact at any time.'
            />
          ) : (
            <ul className="mt-3 divide-y divide-line">
              {facts.map((f) => (
                <li key={f.id} className="flex items-start justify-between gap-2 py-2">
                  <div className="min-w-0">
                    <p className="text-body-sm text-ink">{f.text}</p>
                    <p className="text-caption text-ink-4">updated {relative(f.updated_at)}</p>
                  </div>
                  <button
                    onClick={() => removeFact(f.id)}
                    aria-label={`Delete fact: ${f.text}`}
                    className="shrink-0 rounded p-1.5 text-ink-4 hover:bg-state-danger-soft hover:text-state-danger"
                  >
                    <Trash2 size={14} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>

        {/* ---- security ---- */}
        <Card className="p-4">
          <CardHeader title="Security & privacy" subtitle="How this build protects your data" icon={<Lock size={16} />} />
          <ul className="mt-3 space-y-2.5">
            <Bullet
              title="Owner-scoped data"
              body="Threads, approvals, memory, requests and offers are all filtered by the verified `sub` claim. Cross-user access returns 403."
            />
            <Bullet
              title="No secrets in the browser"
              body="Provider and Supabase keys live only in the backend environment. The client holds a short-lived JWT."
            />
            <Bullet
              title="Approval before every write"
              body="The graph interrupts before execute. Pending actions expire after 24 hours and are never auto-applied."
            />
            <Bullet
              title="Demo data only"
              body="This deployment is not connected to production LoadSaathi Supabase. All marketplace rows are synthetic."
            />
            <Bullet
              title="No audit log"
              body="Agent events are recorded per thread, but there is no immutable audit trail yet."
            />
          </ul>
          <div className="mt-3 flex items-center gap-2">
            <CapabilityBadge state="live" label="JWT auth" />
            <CapabilityBadge state="live" label="Ownership checks" />
            <CapabilityBadge state="not_built" label="Audit trail" />
          </div>
        </Card>
      </div>

      <Sheet open={showAdd} onClose={() => setShowAdd(false)} title="Add a fact to memory">
        <Field label="Fact" htmlFor="new-fact" hint="e.g. “I prefer early morning pickup slots”">
          <Input
            id="new-fact"
            value={newFact}
            onChange={(e) => setNewFact(e.target.value)}
            placeholder="Shipper prefers open body trucks"
            onKeyDown={(e) => e.key === "Enter" && saveFact()}
          />
        </Field>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setShowAdd(false)} disabled={busy}>
            Cancel
          </Button>
          <Button onClick={saveFact} loading={busy} disabled={!newFact.trim()}>
            Save
          </Button>
        </div>
      </Sheet>
    </div>
  );
}

function Row({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-3 py-2">
      <dt className="text-caption text-ink-3">{label}</dt>
      <dd className={`truncate text-body-sm text-ink ${mono ? "font-mono text-caption" : ""}`}>{value}</dd>
    </div>
  );
}

function Bullet({ title, body }: { title: string; body: string }) {
  return (
    <li className="flex gap-2.5">
      <ShieldCheck size={15} className="mt-0.5 shrink-0 text-state-success" aria-hidden />
      <span>
        <span className="block text-body-sm font-medium text-ink">{title}</span>
        <span className="block text-caption text-ink-3">{body}</span>
      </span>
    </li>
  );
}

/* ========================================================================== */
/* Help & capabilities                                                        */
/* ========================================================================== */

function HelpPage() {
  const user = useAuthUser();

  return (
    <div>
      <PageHeader
        eyebrow="Account"
        title="Help & capabilities"
        subtitle="The complete, unvarnished list of what DISHA does — and what it does not."
        actions={<Badge tone="neutral">Build 0.1.0</Badge>}
      />

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="space-y-4">
          {CAPABILITY_GROUPS.map((group) => (
            <Card key={group.title} className="overflow-hidden">
              <div className="border-b border-line px-4 py-3">
                <h2 className="text-h3 font-semibold text-ink">{group.title}</h2>
              </div>
              <ul className="divide-y divide-line">
                {group.ids.map((id) => {
                  const c = CAPABILITIES.find((x) => x.id === id)!;
                  return (
                    <li key={id} className="px-4 py-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-body-sm font-medium text-ink">{c.label}</span>
                        <CapabilityBadge state={c.state} />
                      </div>
                      <p className="mt-1 text-caption text-ink-3">{c.note}</p>
                      <p className="mt-1 font-mono text-caption text-ink-4">{c.source}</p>
                    </li>
                  );
                })}
              </ul>
            </Card>
          ))}
        </div>

        <div className="space-y-4">
          <Card className="p-4">
            <CardHeader title="How to use DISHA" icon={<Sparkles size={15} />} />
            <ol className="mt-2 space-y-2 text-caption text-ink-2">
              {[
                "Describe the task in your own words on the Assistant screen.",
                "Watch the pipeline: understand → discover → rank → coordinate.",
                "Read the ranked candidates and the factor breakdown.",
                "If an approval card appears, review the payload, then approve or reject.",
                "Every step stays available under Activity.",
              ].map((s, i) => (
                <li key={i} className="flex gap-2">
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-nv-100 text-[0.625rem] font-bold text-ink-2">
                    {i + 1}
                  </span>
                  {s}
                </li>
              ))}
            </ol>
          </Card>

          <Card className="p-4">
            <CardHeader title="Build information" icon={<Info size={15} />} />
            <dl className="mt-2 divide-y divide-line">
              <Row label="Account" value={user.user_id} mono />
              <Row label="Role" value={user.role} />
              <Row label="Mode" value="Demo (synthetic data)" />
              <Row label="Planner" value="Deterministic demo provider" />
              <Row label="Store" value="SQLite demo store" />
            </dl>
          </Card>

          <Card className="p-4">
            <CardHeader title="Something wrong?" icon={<LogOut size={15} />} />
            <p className="mt-1 text-caption text-ink-3">
              If a screen shows "unavailable", the backend genuinely cannot compute that value. If a
              screen shows "not built", it was deliberately not faked. Nothing is silently mocked.
            </p>
            <Link
              to="operations/health"
              className="mt-2 inline-block text-caption font-semibold text-bl-700 hover:underline"
            >
              Check system health →
            </Link>
          </Card>
        </div>
      </div>
    </div>
  );
}
