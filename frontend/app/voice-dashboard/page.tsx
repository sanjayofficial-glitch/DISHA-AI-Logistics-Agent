/** Full page integration with both voice command panel and behavior dashboard. */

import VoiceAICommandPanel from "@/components/VoiceAICommandPanel"
import UserBehaviorDashboard from "@/components/UserBehaviorDashboard"

export default function VoiceDashboardPage() {
  return (
    <div className="min-h-screen bg-background p-6">
      <VoiceAICommandPanel />
      <UserBehaviorDashboard />
    </div>
  )
}