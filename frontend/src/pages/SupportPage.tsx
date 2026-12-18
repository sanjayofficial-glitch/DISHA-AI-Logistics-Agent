import { useCallback, useEffect, useState } from "react";
import { supportCreateTicket, supportListTickets, Ticket } from "../lib/api";
import { DemoBadge } from "../components/DemoBadge";
import { GlassCard } from "../components/ui/GlassCard";
import { EmptyState } from "../components/ui/EmptyState";
import { StatusPill } from "../components/ui/StatusPill";
import { AlertTriangle, Send, RefreshCw } from "lucide-react";

function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  } catch {
    return iso;
  }
}

export function SupportPage() {
  const [subject, setSubject] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState("medium");
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [busy, setBusy] = useState(false);
  const [statusLine, setStatusLine] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await supportListTickets();
      setTickets(res.tickets);
    } catch (e) {
      setError(e instanceof Error ? e.message : "failed to load tickets");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function submit() {
    if (!subject.trim()) {
      setError("Subject is required");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await supportCreateTicket({
        subject: subject.trim(),
        description: description.trim(),
        priority,
      });
      setStatusLine(`Ticket created: ${res.ticket.id}`);
      setSubject("");
      setDescription("");
      setPriority("medium");
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "ticket creation failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="max-w-3xl mx-auto py-6 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-bold text-slate-50 flex items-center gap-2">
            <AlertTriangle size={16} className="text-amber-400" />
            Customer Support
          </h1>
          <DemoBadge />
        </div>
        <button
          onClick={refresh}
          disabled={busy}
          className="press px-4 py-2 rounded-lg bg-disha-600 hover:bg-disha-500 text-white disabled:opacity-40 transition-colors min-h-[44px]"
        >
          <RefreshCw size={14} className={busy ? "animate-spin" : ""} />
        </button>
      </div>

      {error && <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-red-400 text-sm">{error}</div>}
      {statusLine && <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-emerald-300 text-sm">{statusLine}</div>}

      <GlassCard className="p-5">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-4">New support ticket</h2>
        <div className="grid lg:grid-cols-2 gap-4">
          <div className="space-y-2">
            <label htmlFor="support-subject" className="text-[10px] uppercase tracking-wide text-slate-500">Subject</label>
            <input
              id="support-subject"
              required
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              placeholder="e.g. Payment charged twice for the same booking"
              className="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-sm focus:outline-none focus:border-disha-600/60 w-full"
            />
          </div>
          <div className="space-y-2">
            <label htmlFor="support-priority" className="text-[10px] uppercase tracking-wide text-slate-500">Priority</label>
            <select
              id="support-priority"
              value={priority}
              onChange={(e) => setPriority(e.target.value as "low" | "medium" | "high")}
              className="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-sm focus:outline-none focus:border-disha-600/60 w-full"
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>
          </div>
        </div>
        <div className="mt-4">
          <label htmlFor="support-description" className="text-[10px] uppercase tracking-wide text-slate-500 block mb-1">Description</label>
          <textarea
            id="support-description"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Describe your issue in detail…"
            rows={4}
            className="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-sm focus:outline-none focus:border-disha-600/60 w-full"
          />
        </div>
        <button
          onClick={submit}
          disabled={busy || !subject.trim()}
          className="press w-full flex items-center justify-center gap-2 mt-4 bg-disha-600 hover:bg-disha-500 text-white rounded-xl px-4 py-2.5 text-sm font-semibold disabled:opacity-40 transition-colors min-h-[44px] shadow-glow-amber"
        >
          <Send size={14} /> Submit ticket
        </button>
      </GlassCard>

      <GlassCard className="p-5">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-4">Your tickets</h2>
        {tickets.length === 0 && (
          <EmptyState
            icon={<AlertTriangle size={22} />}
            title="No support tickets yet"
            description="Create one above and Disha’s support team will review it."
          />
        )}
        <div className="space-y-3">
          {tickets.map((t) => (
            <div key={t.id} className="group glass rounded-xl border-b-0 p-4 lift hover:border-white/20">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="text-sm font-semibold text-slate-100">{t.subject}</div>
                  <div className="text-xs text-slate-400 mt-0.5">{t.description || "—"}</div>
                  <div className="text-[10px] font-mono text-slate-500 mt-1">{t.id}</div>
                </div>
                <div className="flex flex-col items-end gap-2">
                  <StatusPill status={t.status} />
                  <div className="text-[10px] text-slate-500">{formatDate(t.created_at)}</div>
                </div>
              </div>
              <div className="text-xs text-slate-400 mt-1">
                Priority: <span className="text-slate-300">{priorityLabel(t.priority)}</span>
              </div>
            </div>
          ))}
        </div>
      </GlassCard>
    </div>
  );
}

function priorityLabel(p: string): string {
  switch (p) {
    case "high": return "High";
    case "medium": return "Medium";
    case "low": return "Low";
    default: return p;
  }
}
