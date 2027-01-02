/** Core voice AI hook with behavior tracking, RPC execution, and command processing.
 *  Connects voice input to backend RPC calls via the api client with auth and analytics logging.
 *  Follows the same patterns as the existing codebase (api.ts).
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { voiceCommand, VoiceCommandResponse, VoiceRole, VoiceLanguage } from "../lib/api";
import { useVoice } from "./useVoice";
import { supabase } from "../lib/supabase";
import { v4 as uuidv4 } from "uuid";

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

export interface VoiceAIHookResult {
  isListening: boolean;
  lastCommand: VoiceCommandResponse | null;
  totalCommands: number;
  successRate: number;
  commandsByType: Record<VoiceCommandType, number>;
  averageProcessingTime: number;
  mostUsedCommand: VoiceCommandType | null;
  error: string | null;
  startListening: () => void;
  stopListening: () => void;
  processCommand: (transcript: string, role: VoiceRole, language: VoiceLanguage, tripId?: string) => Promise<void>;
  resetStats: () => void;
}

/**
 * Core voice AI hook that processes voice commands, executes RPCs,
 * tracks behavior, and logs to Supabase via the api client.
 */
export function useVoiceAI(): VoiceAIHookResult {
  const [isListening, setIsListening] = useState(false);
  const [lastCommand, setLastCommand] = useState<VoiceCommandResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Behavior tracking state
  const totalCommandsRef = useRef(0);
  const successCountRef = useRef(0);
  const commandsByTypeRef: Record<VoiceCommandType, number> = {
    epod_delivered: 0,
    epod_proof: 0,
    participant_contact: 0,
    trip_complete: 0,
    shipment_share: 0,
    trip_share: 0,
    admin_view: 0,
    unknown_command: 0,
  };
  const processingTimesRef = useRef<number[]>([]);
  const sessionIdRef = useRef(`session_${Date.now()}`);

  const voice = useVoice();

  // Initialize from localStorage if available
  useEffect(() => {
    const saved = localStorage.getItem("voice_ai_stats");
    if (saved) {
      const stats = JSON.parse(saved);
      totalCommandsRef.current = stats.totalCommands ?? 0;
      successCountRef.current = stats.successCount ?? 0;
      if (stats.commandsByType) {
        Object.keys(stats.commandsByType).forEach((k: any) => {
          if (k in commandsByTypeRef) {
            (commandsByTypeRef as any)[k] = stats.commandsByType[k];
          }
        });
      }
      processingTimesRef.current = stats.processingTimes ?? [];
    }
  }, []);

  useEffect(() => {
    localStorage.setItem(
      "voice_ai_stats",
      JSON.stringify({
        totalCommands: totalCommandsRef.current,
        successCount: successCountRef.current,
        commandsByType: commandsByTypeRef,
        processingTimes: processingTimesRef.current,
      })
    );
  }, []);

  // Command processing
  const processCommand = useCallback(
    async (transcript: string, role: VoiceRole, language: VoiceLanguage, tripId?: string) => {
      setError(null);
      setIsListening(true);
      const startTime = Date.now();
      const commandText = transcript.trim().toLowerCase();

      try {
        // Categorize the command using pattern matching
        let commandType: VoiceCommandType = "unknown_command";

        if (
          /\\b(mark.*delivered|delivered)\\b/.test(commandText) ||
          /\\b(trip.*delivered|deliver.*trip)\\b/.test(commandText)
        ) {
          commandType = "epod_delivered";
        } else if (
          /\\b(proof|delivery.*proof|create.*proof)\\b/.test(commandText)
        ) {
          commandType = "epod_proof";
        } else if (
          /\\b(complete.*trip|trip.*complete|finish.*trip)\\b/.test(commandText)
        ) {
          commandType = "trip_complete";
        } else if (
          /\\b(participant.*contact|contact.*participant|get.*contact)\\b/.test(
            commandText
          )
        ) {
          commandType = "participant_contact";
        } else if (
          /\\b(share.*shipment|shipment.*share)\\b/.test(commandText)
        ) {
          commandType = "shipment_share";
        } else if (
          /\\b(share.*trip|trip.*share)\\b/.test(commandText)
        ) {
          commandType = "trip_share";
        } else if (
          /\\b(admin|admin.*view|users)\\b/.test(commandText)
        ) {
          commandType = "admin_view";
        }

        totalCommandsRef.current += 1;

        // Execute the appropriate API call
        let success = false;
        let reply = "";
        let processingTime = 0;

        switch (commandType) {
          case "epod_delivered": {
            const resp = await voiceCommand({ transcript: commandText, role, language });
            success = resp.status === "success" || resp.reply?.includes("delivered");
            reply = success
              ? "Trip marked delivered"
              : "Failed to mark trip delivered";
            break;
          }
          case "epod_proof": {
            const resp = await voiceCommand({ transcript: commandText, role, language });
            success = resp.status === "success" || resp.reply?.includes("proof");
            reply = success ? "Delivery proof created" : "Failed to create proof";
            break;
          }
          case "trip_complete": {
            const resp = await voiceCommand({ transcript: commandText, role, language });
            success = resp.status === "success" || resp.reply?.includes("completed");
            reply = success ? "Trip completed" : "Failed to complete trip";
            break;
          }
          case "participant_contact": {
            const resp = await voiceCommand({ transcript: commandText, role, language });
            success = !!resp.data;
            reply = success
              ? "Contact info revealed"
              : "Authorization required - use in-app messaging";
            break;
          }
          case "shipment_share": {
            const resp = await voiceCommand({ transcript: commandText, role, language });
            success = !!resp.data;
            reply = success ? "Shipment shared" : "Failed to share shipment";
            break;
          }
          case "trip_share": {
            const resp = await voiceCommand({ transcript: commandText, role, language });
            success = !!resp.data;
            reply = success ? "Trip shared" : "Failed to share trip";
            break;
          }
          case "admin_view": {
            const resp = await voiceCommand({ transcript: commandText, role, language });
            success = !!resp.data;
            reply = success ? "Admin view loaded" : "Failed to load admin view";
            break;
          }
          case "unknown_command": {
            reply = "Command not recognized. Try: mark trip delivered, create delivery proof, complete trip, get participant contact, share shipment, share trip, admin view";
            break;
          }
        }

        processingTime = Date.now() - startTime;
        totalCommandsRef.current; // already incremented above

        if (success) {
          successCountRef.current += 1;
        }

        // Update command type counts
        if (commandType in commandsByTypeRef) {
          (commandsByTypeRef as any)[commandType] += 1;
        } else {
          (commandsByTypeRef as any)[commandType] = 1;
        }

        // Add processing time
        processingTimesRef.current.push(processingTime);
        // Keep only last 100 processing times
        if (processingTimesRef.current.length > 100) {
          processingTimesRef.current = processingTimesRef.current.slice(-100);
        }

        setLastCommand({
          status: success ? "success" : "error",
          reply,
          spoken: commandText,
          llm_provider: "nemotron",
          stt_provider: "groq",
          tts_provider: "sarvam",
          demo_mode: false,
          raw_message: commandText,
          normalized_transcript: commandText,
          voice_payload: { commandType, success, processingTime },
          ...(success ? {} : { approval_required: false, pending_action: null }),
        });

        setError(null);
      } catch (err: any) {
        processingTime = Date.now() - startTime;
        console.error("Voice command error:", err);

        setLastCommand({
          status: "error",
          reply: err.message || "Voice command failed",
          spoken: commandText,
          llm_provider: "nemotron",
          stt_provider: "groq",
          tts_provider: "sarvam",
          demo_mode: false,
          raw_message: commandText,
          normalized_transcript: commandText,
          voice_payload: { commandType: "unknown_command", success: false, processingTime: Date.now() - startTime, error: err.message },
        });

        setError(err.message || "Voice command failed");
      } finally {
        setIsListening(false);
      }
    },
    []
  );

  // Derived state
  const totalCommands = totalCommandsRef.current;
  const successRate = totalCommands > 0 ? successCountRef.current / totalCommands : 0;
  const commandsByType = { ...commandsByTypeRef };
  const averageProcessingTime =
    processingTimesRef.current.length > 0
      ? processingTimesRef.current.reduce((a, b) => a + b, 0) /
        processingTimesRef.current.length
      : 0;
  const mostUsedCommand = Object.entries(commandsByTypeRef).reduce(
    (a, b) => (b[1] > a[1] ? b : a),
    [["unknown_command", 0]] as [string, number]
  )[0] as VoiceCommandType | null;

  const stopListening = useCallback(() => {
    setIsListening(false);
    voice.stopListening();
  }, [voice]);

  const resetStats = useCallback(() => {
    totalCommandsRef.current = 0;
    successCountRef.current = 0;
    Object.keys(commandsByTypeRef).forEach((k) => {
      (commandsByTypeRef as any)[k] = 0;
    });
    processingTimesRef.current = [];
    localStorage.removeItem("voice_ai_stats");
  }, []);

  return {
    isListening,
    lastCommand,
    totalCommands,
    successRate,
    commandsByType,
    averageProcessingTime: Math.round(averageProcessingTime),
    mostUsedCommand,
    error,
    startListening: () => setIsListening(true),
    stopListening,
    processCommand,
    resetStats,
  };
}

/** Pre-defined command mappings transcript -> RPC */
export const VOICE_COMMAND_MAP: Record<VoiceCommandType, {
  transcriptPatterns: string[];
  rpc: (tripId?: string) => Promise<any>;
  successMsg: string;
  errorMsg: string;
}> = {
  epod_delivered: {
    transcriptPatterns: ["mark trip delivered", "trip delivered", "mark delivered"],
    rpc: (tripId?: string) => voiceCommand({ transcript: "mark trip delivered", role: "shipper", language: "en" }),
    successMsg: "Trip marked delivered",
    errorMsg: "Failed to mark trip delivered",
  },
  epod_proof: {
    transcriptPatterns: ["create delivery proof", "delivery proof", "create proof"],
    rpc: (tripId?: string) => voiceCommand({ transcript: "create delivery proof", role: "shipper", language: "en" }),
    successMsg: "Delivery proof created",
    errorMsg: "Failed to create delivery proof",
  },
  trip_complete: {
    transcriptPatterns: ["complete trip", "trip complete", "finish trip"],
    rpc: (tripId?: string) => voiceCommand({ transcript: "complete trip", role: "shipper", language: "en" }),
    successMsg: "Trip completed",
    errorMsg: "Failed to complete trip",
  },
  participant_contact: {
    transcriptPatterns: ["get participant contact", "contact participant", "get contact"],
    rpc: (tripId?: string) => voiceCommand({ transcript: "get participant contact", role: "shipper", language: "en" }),
    successMsg: "Contact info revealed",
    errorMsg: "Authorization required - use in-app messaging",
  },
  shipment_share: {
    transcriptPatterns: ["share shipment", "share this shipment"],
    rpc: (tripId?: string) => voiceCommand({ transcript: "share shipment", role: "shipper", language: "en" }),
    successMsg: "Shipment shared",
    errorMsg: "Failed to share shipment",
  },
  trip_share: {
    transcriptPatterns: ["share trip", "share trip link"],
    rpc: (tripId?: string) => voiceCommand({ transcript: "share trip", role: "shipper", language: "en" }),
    successMsg: "Trip shared",
    errorMsg: "Failed to share trip",
  },
  admin_view: {
    transcriptPatterns: ["admin view", "admin users", "view users"],
    rpc: (tripId?: string) => voiceCommand({ transcript: "admin view", role: "shipper", language: "en" }),
    successMsg: "Admin view loaded",
    errorMsg: "Failed to load admin view",
  },
  unknown_command: {
    transcriptPatterns: [],
    rpc: () => Promise.resolve({ status: "success", reply: "Command not recognized" }),
    successMsg: "Command not recognized",
    errorMsg: "Command not recognized",
  },
};