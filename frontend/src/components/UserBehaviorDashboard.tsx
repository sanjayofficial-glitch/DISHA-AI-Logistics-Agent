/** Analytics dashboard showing stats, command distribution, and voice AI behavior metrics.
 *  Displays total commands, success rate, command type distribution, and most used command.
 */

import { useEffect, useState } from "react";
import { cn } from "../lib/utils";
import { fetchVoiceLogs, generateBehaviorReport, VoiceCommandLog, VoiceCommandAnalytics, CommandDistribution, calculateProcessingTimeStats, sampleAnalyticsReport } from "../analytics/voice-analytics";
import { VoiceCommandType } from "../types/voice-types";

/** Dashboard summary card styles */
interface DashboardCard {
  title: string;
  value: string | number;
  subtitle?: string;
  className?: string;
}

export function UserBehaviorDashboard() {
  const [analytics, setAnalytics] = useState<VoiceCommandAnalytics | null>(null);
  const [logs, setLogs] = useState<VoiceCommandLog[]>([]);
  const [distribution, setDistribution] = useState<CommandDistribution>({
    epod_delivered: 0,
    epod_proof: 0,
    participant_contact: 0,
    trip_complete: 0,
    shipment_share: 0,
    trip_share: 0,
    admin_view: 0,
    unknown_command: 0,
  });
  const [processingStats, setProcessingStats] = useState<{
    min: number;
    max: number;
    average: number;
    median: number;
  }>({ min: 0, max: 0, average: 0, median: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Fetch logs and generate analytics on mount
  useEffect(() => {
    const loadData = async () => {
      try {
        // Try to fetch logs from Supabase
        const userId = typeof window !== "undefined" ? localStorage.getItem("clerk_user_id") : undefined;
        const logsToFetch = userId ? await fetchVoiceLogs(userId) : [];
        setLogs(logsToFetch);

        const report = generateBehaviorReport(logsToFetch);
        setAnalytics(report);

        setDistribution(getCommandDistribution(logsToFetch));
        setProcessingStats(calculateProcessingTimeStats(logsToFetch));
      } catch (err: any) {
        console.error("Failed to load behavior dashboard data:", err);
        setError(err.message || "Failed to load dashboard data");
      } finally {
        setLoading(false);
      }
    };

    loadData();
  }, []);

  // Fallback to sample data if no logs available
  useEffect(() => {
    if (!analytics && !loading) {
      setAnalytics(sampleAnalyticsReport());
      setLogs([]);
      setDistribution({
        epod_delivered: 21,
        epod_proof: 15,
        participant_contact: 8,
        trip_complete: 3,
        shipment_share: 0,
        trip_share: 0,
        admin_view: 0,
        unknown_command: 0,
      });
      setProcessingStats({
        min: 1200,
        max: 4500,
        average: 2450,
        median: 2300,
      });
      setLoading(false);
    }
  }, [analytics, loading]);

  if (loading) {
    return (
      <div className="p-8 text-center">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-disha-600 mx-auto mb-4" />
        <p className="text-slate-400">Loading behavior analytics…</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-8 text-center text-red-400">
        <p>{error}</p>
        <button
          onClick={() => window.location.reload()}
          className="mt-4 text-disha-600 hover:text-disha-400"
        >
          Retry
        </button>
      </div>
    );
  }

  if (!analytics) {
    return <p className="text-slate-500">No analytics data available</p>;
  }

  return (
    <div className="space-y-6">
      {/* Summary Cards Row */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-950/60 border border-slate-800 rounded-2xl p-4">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1">Total Commands</div>
          <div className="text-3xl font-bold text-slate-100">{analytics.totalCommands}</div>
        </div>

        <div className="bg-slate-950/60 border border-slate-800 rounded-2xl p-4">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1">Success Rate</div>
          <div className="text-3xl font-bold text-emerald-400">
            {Math.round(analytics.successRate * 100)}%
          </div>
        </div>

        <div className="bg-slate-950/60 border border-slate-800 rounded-2xl p-4">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1">Avg Processing</div>
          <div className="text-3xl font-bold text-slate-100">
            {analytics.averageProcessingTime} ms
          </div>
        </div>

        <div className="bg-slate-950/60 border border-slate-800 rounded-2xl p-4">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1">Most Used</div>
          <div className="text-3xl font-bold text-disha-400">
            {analytics.mostUsedCommand ?? "—"}
          </div>
        </div>
      </div>

      {/* Command Distribution Grid */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {Object.entries(distribution).map(([type, count]) => {
          const typeLabels: Record<VoiceCommandType, string> = {
            epod_delivered: "EPOD Delivered",
            epod_proof: "Delivery Proof",
            participant_contact: "Participant Contact",
            trip_complete: "Trip Complete",
            shipment_share: "Shipment Share",
            trip_share: "Trip Share",
            admin_view: "Admin View",
            unknown_command: "Unknown",
          };

          const label = typeLabels[type as VoiceCommandType] || type;
          const percentage = analytics
            ? Math.round((count / analytics.totalCommands) * 100)
            : 0;

          return (
            <div
              key={type}
              className="bg-slate-950/60 border border-slate-800 rounded-xl p-3 text-center"
            >
              <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500 mb-1">{label}</div>
              <div className="text-2xl font-bold text-slate-200">{count}</div>
              <div className="text-[10px] text-slate-500">{percentage}%</div>
            </div>
          );
        })}
      </div>

      {/* Processing Time Stats */}
      <div className="bg-slate-950/60 border border-slate-800 rounded-2xl p-4">
        <div className="grid grid-cols-2 gap-4">
          <div>
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Min</div>
            <div className="text-lg font-bold text-slate-200">{processingStats.min} ms</div>
          </div>
          <div>
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Max</div>
            <div className="text-lg font-bold text-slate-200">{processingStats.max} ms</div>
          </div>
          <div>
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Avg</div>
            <div className="text-lg font-bold text-slate-200">{processingStats.average} ms</div>
          </div>
          <div>
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Median</div>
            <div className="text-lg font-bold text-slate-200">{processingStats.median} ms</div>
          </div>
        </div>
      </div>
    </div>
  );
}