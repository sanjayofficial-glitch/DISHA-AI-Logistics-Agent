/** Microphone consent modal - handles microphone permission requirement
 *  with LocalStorage persistence and auto-show after auth.
 */

import { useEffect, useState } from "react";

export function VoicePermissionModal({
  onConsentGiven,
  onConsentDenied,
}: {
  onConsentGiven: () => void;
  onConsentDenied: () => void;
}) {
  const [hasConsent, setHasConsent] = useState<boolean | null>(null);
  const [showModal, setShowModal] = useState<boolean>(true);

  // Check localStorage for persisted consent
  useEffect(() => {
    const stored = localStorage.getItem("disha_voice_consent");
    if (stored === "given") {
      setHasConsent(true);
      setShowModal(false);
      onConsentGiven();
    } else if (stored === "denied") {
      setHasConsent(false);
      setShowModal(false);
      onConsentDenied();
    } else {
      setShowModal(true);
    }
  }, [onConsentGiven, onConsentDenied]);

  // Handle user granting consent
  const handleConsentGiven = () => {
    localStorage.setItem("disha_voice_consent", "given");
    setHasConsent(true);
    setShowModal(false);
    onConsentGiven();
  };

  // Handle user denying consent
  const handleConsentDenied = () => {
    localStorage.setItem("disha_voice_consent", "denied");
    setHasConsent(false);
    setShowModal(false);
    onConsentDenied();
  };

  if (!showModal) {
    return null;
  }

  return (
    <div
      className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50 flex items-center justify-center"
    >
      <div className="bg-slate-950/90 border border-slate-800 rounded-2xl p-8 max-w-md w-full text-center">
        <div className="text-6xl mb-4">🎤</div>
        <h3 className="text-xl font-bold text-slate-100 mb-2">
          Microphone Permission
        </h3>
        <p className="text-slate-400 mb-6">
          Disha needs microphone access to listen to your voice commands.
        </p>
        <div className="space-y-4">
          <button
            onClick={handleConsentGiven}
            className="press w-full flex items-center justify-center gap-2 bg-disha-600 text-white font-semibold rounded-xl py-2.5 transition-colors"
          >
            <Mic size={14} /> Allow
          </button>
          <button
            onClick={handleConsentDenied}
            className="press w-full flex items-center justify-center gap-2 border border-slate-700 text-slate-300 rounded-xl py-2.5 transition-colors hover:bg-slate-800/60"
          >
            <X size={14} /> Deny
          </button>
        </div>
      </div>
    </div>
  );
}