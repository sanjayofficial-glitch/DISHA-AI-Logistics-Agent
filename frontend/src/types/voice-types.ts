/** Complete TypeScript type definitions for the Voice AI system.
 *  Maps to Supabase voice_command_logs table and RPC response schemas.
 */

export type VoiceCommandType =
  | "epod_delivered"
  | "epod_proof"
  | "trip_complete"
  | "participant_contact"
  | "shipment_share"
  | "trip_share"
  | "admin_view"
  | "unknown";

export interface VoiceCommandLog {
  id: string;
  user_id: string;
  command_type: VoiceCommandType;
  command_text: string;
  success: boolean;
  processing_time: number;
  trip_id?: string;
  proof_id?: string;
  user_id_target?: string;
  session_id: string;
  created_at: string;
}

export interface VoiceCommandAnalytics {
  totalCommands: number;
  successRate: number;
  commandsByType: Record<VoiceCommandType, number>;
  averageProcessingTime: number;
  mostUsedCommand: VoiceCommandType | null;
  sessionCount: number;
}

export interface CommandDistribution {
  epod_delivered: number;
  epod_proof: number;
  participant_contact: number;
  trip_complete: number;
  shipment_share: number;
  trip_share: number;
  admin_view: number;
  unknown_command: number;
}

export interface ProcessingTimeStats {
  min: number;
  max: number;
  average: number;
  median: number;
}

export interface VoiceSessionInfo {
  sessionId: string;
  startTime: string;
  endTime?: string;
  totalCommands: number;
  successCount: number;
  commands: VoiceCommandLog[];
}

export interface VoiceRPCOptions {
  tripId?: string;
  userIdTarget?: string;
}

export interface RPCResponse<T = any> {
  data: T | null;
  error: string | null;
  success: boolean;
}

export type VoiceRole = "shipper" | "trucker";
export type VoiceMode = "guided" | "freeform";
export type VoiceLanguage = "en" | "hi" | "od";
export type VoiceStatus = "collecting" | "confirming" | "done";
export type VoicePhase = "search" | "offer";

export interface VoiceResult {
  type: "request_created" | "load_search" | "offer_created" | "epod_delivered" | "epod_proof" | "trip_complete";
  request?: any;
  candidates?: any[];
  count?: number;
  offer?: any;
}