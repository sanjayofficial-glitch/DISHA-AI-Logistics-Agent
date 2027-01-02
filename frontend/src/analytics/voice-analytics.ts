/** Supabase logging, behavior reports, and analytics generation for voice AI.
 *  Handles voice command logging to Supabase and report generation.
 */

import { supabase } from "../lib/supabase";
import { VoiceCommandLog, VoiceCommandType, VoiceCommandAnalytics, CommandDistribution, ProcessingTimeStats, VoiceResult } from "../types/voice-types";

/** Log a voice command to Supabase voice_command_logs table */
export async function logVoiceCommand(
  userId: string,
  commandType: VoiceCommandType,
  commandText: string,
  success: boolean,
  processingTime: number,
  tripId?: string,
  proofId?: string,
  userIdTarget?: string,
  sessionId?: string
): Promise<VoiceCommandLog> {
  const id = sessionId ?? `log_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;

  const { data, error } = await supabase
    .from("voice_command_logs")
    .insert({
      id,
      user_id: userId,
      command_type: commandType,
      command_text: commandText,
      success,
      processing_time: processingTime,
      trip_id: tripId,
      proof_id: proofId,
      user_id_target: userIdTarget,
      session_id: sessionId,
      created_at: new Date().toISOString(),
    })
    .select()
    .single();

  if (error) {
    console.error("Failed to log voice command:", error);
    throw error;
  }

  return data as VoiceCommandLog;
}

/** Generate a behavior report from logged commands */
export function generateBehaviorReport(
  logs: VoiceCommandLog[]
): VoiceCommandAnalytics {
  const totalCommands = logs.length;
  const successCount = logs.filter((log) => log.success).length;
  const successRate = totalCommands > 0 ? successCount / totalCommands : 0;

  // Count commands by type
  const commandsByType: Record<VoiceCommandType, number> = {
    epod_delivered: 0,
    epod_proof: 0,
    participant_contact: 0,
    trip_complete: 0,
    shipment_share: 0,
    trip_share: 0,
    admin_view: 0,
    unknown_command: 0,
  };

  const processingTimes: number[] = [];

  logs.forEach((log) => {
    if (log.command_type in commandsByType) {
      commandsByType[log.command_type] += 1;
    }
    processingTimes.push(log.processing_time);
  });

  // Calculate average processing time
  const averageProcessingTime =
    processingTimes.length > 0
      ? processingTimes.reduce((a, b) => a + b, 0) / processingTimes.length
      : 0;

  // Find most used command
  const mostUsedCommand = Object.entries(commandsByType).reduce(
    (a, b) => (b[1] > a[1] ? b : a),
    [["unknown_command", 0]] as [string, number]
  )[0] as VoiceCommandType | null;

  return {
    totalCommands,
    successRate,
    commandsByType,
    averageProcessingTime: Math.round(averageProcessingTime),
    mostUsedCommand,
    sessionCount: 0, // Will be calculated per session
  };
}

/** Get command distribution summary */
export function getCommandDistribution(
  logs: VoiceCommandLog[]
): CommandDistribution {
  const distribution: CommandDistribution = {
    epod_delivered: 0,
    epod_proof: 0,
    participant_contact: 0,
    trip_complete: 0,
    shipment_share: 0,
    trip_share: 0,
    admin_view: 0,
    unknown_command: 0,
  };

  logs.forEach((log) => {
    if (log.command_type in distribution) {
      distribution[log.command_type as keyof CommandDistribution] += 1;
    }
  });

  return distribution;
}

/** Calculate processing time statistics */
export function calculateProcessingTimeStats(
  logs: VoiceCommandLog[]
): ProcessingTimeStats {
  const times = logs.map((log) => log.processing_time).sort(
    (a, b) => a - b
  );

  const min = times.length > 0 ? times[0] : 0;
  const max = times.length > 0 ? times[times.length - 1] : 0;
  const average =
    times.length > 0
      ? times.reduce((a, b) => a + b, 0) / times.length
      : 0;

  // Median
  const middle = Math.floor(times.length / 2);
  const median =
    times.length % 2 === 0
      ? (times[middle - 1] + times[middle]) / 2
      : times[middle];

  return { min, max, average: Math.round(average), median };
}

/** Fetch voice command logs from Supabase for a user/session */
export async function fetchVoiceLogs(
  userId: string,
  sessionId?: string,
  limit?: number
): Promise<VoiceCommandLog[]> {
  let query = supabase.from("voice_command_logs").select("*").eq("user_id", userId);

  if (sessionId) {
    query = query.eq("session_id", sessionId);
  }

  if (limit) {
    query = query.limit(limit);
  }

  const { data, error } = await query.order("created_at", { ascending: false });

  if (error) {
    console.error("Failed to fetch voice logs:", error);
    throw error;
  }

  return data as VoiceCommandLog[];
}

/** Generate a sample analytics report format */
export function sampleAnalyticsReport(): VoiceCommandAnalytics {
  return {
    totalCommands: 47,
    successRate: 0.83,
    commandsByType: {
      epod_delivered: 21,
      epod_proof: 15,
      participant_contact: 8,
      trip_complete: 3,
      shipment_share: 0,
      trip_share: 0,
      admin_view: 0,
      unknown_command: 0,
    },
    averageProcessingTime: 2450,
    mostUsedCommand: "epod_delivered",
    sessionCount: 0,
  };
}

/** Export type for report metadata */
export interface AnalyticsReport {
  totalCommands: number;
  successRate: number;
  commandsByType: Record<string, number>;
  averageProcessingTime: number;
  mostUsedCommand: string;
  sessionCount: number;
  generatedAt: string;
}