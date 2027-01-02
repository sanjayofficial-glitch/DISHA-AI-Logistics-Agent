/** Global event dispatcher for voice events.
 *  Dispatches voice command events for tracking, analytics, and
 *  real-time updates across the application.
 */

export type VoiceEventType =
  | "command_processed"
  | "command_success"
  | "command_error"
  | "listening_started"
  | "listening_stopped"
  | "session_started"
  | "session_ended";

export interface VoiceEvent {
  id: string;
  type: VoiceEventType;
  timestamp: string;
  userId: string;
  sessionId: string;
  commandType?: VoiceCommandType;
  commandText?: string;
  success?: boolean;
  processingTime?: number;
  tripId?: string;
}

export type VoiceEventListener = (event: VoiceEvent) => void;

export class VoiceEventDispatcher {
  private listeners: VoiceEventListener[] = [];
  private eventCounter = 0;

  /** Subscribe to voice events */
  subscribe(listener: VoiceEventListener): () => void {
    this.listeners.push(listener);
    return () => {
      this.listeners = this.listeners.filter((l) => l !== listener);
    };
  }

  /** Dispatch a voice event to all subscribers */
  dispatch(event: Omit<VoiceEvent, "id">): void {
    const voiceEvent: VoiceEvent = {
      id: `event_${this.eventCounter++}`,
      timestamp: new Date().toISOString(),
      ...event,
    };

    this.listeners.forEach((listener) => {
      try {
        listener(voiceEvent);
      } catch (err) {
        console.error("Error in voice event listener:", err);
      }
    });
  }

  /** Start listening event */
  startListening(userId: string, sessionId: string): void {
    this.dispatch({
      type: "listening_started",
      userId,
      sessionId,
    });
  }

  /** Stop listening event */
  stopListening(userId: string, sessionId: string): void {
    this.dispatch({
      type: "listening_stopped",
      userId,
      sessionId,
    });
  }

  /** Command processed event */
  commandProcessed(
    userId: string,
    sessionId: string,
    commandType: VoiceCommandType,
    commandText: string,
    success: boolean,
    processingTime: number,
    tripId?: string
  ): void {
    this.dispatch({
      type: "command_processed",
      userId,
      sessionId,
      commandType,
      commandText,
      success,
      processingTime,
      tripId,
    });
  }

  /** Session started event */
  sessionStarted(userId: string, sessionId: string): void {
    this.dispatch({
      type: "session_started",
      userId,
      sessionId,
    });
  }

  /** Session ended event */
  sessionEnded(userId: string, sessionId: string): void {
    this.dispatch({
      type: "session_ended",
      userId,
      sessionId,
    });
  }
}

/** Global instance */
export const voiceEventDispatcher = new VoiceEventDispatcher();

/** Hook to subscribe to voice events */
export function useVoiceEvents(
  handlers: Partial<Record<VoiceEventType, (event: VoiceEvent) => void>>
): () => void {
  useEffect(() => {
    if (handlers.listenningStarted) {
      voiceEventDispatcher.subscribe(
        (event) => {
          if (event.type === "listening_started") {
            handlers.listenningStarted(event);
          }
        }
      );
    }
    if (handlers.listenningStopped) {
      voiceEventDispatcher.subscribe(
        (event) => {
          if (event.type === "listening_stopped") {
            handlers.listenningStopped(event);
          }
        }
      );
    }
    if (handlers.commandProcessed) {
      voiceEventDispatcher.subscribe(
        (event) => {
          if (event.type === "command_processed") {
            handlers.commandProcessed(event);
          }
        }
      );
    }
    if (handlers.sessionStarted) {
      voiceEventDispatcher.subscribe(
        (event) => {
          if (event.type === "session_started") {
            handlers.sessionStarted(event);
          }
        }
      );
    }
    if (handlers.sessionEnded) {
      voiceEventDispatcher.subscribe(
        (event) => {
          if (event.type === "session_ended") {
            handlers.sessionEnded(event);
          }
        }
      );
    }

    return () => {
      voiceEventDispatcher.unsubscribeAll?.();
    };
  }, [handlers]);
}