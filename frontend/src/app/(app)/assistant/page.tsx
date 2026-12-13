import { Mic } from "lucide-react";
import { EmptyState } from "@/components/ui/EmptyState";
import { labels } from "@/i18n/labels";

export default function Page() {
  return (
    <EmptyState
      icon={Mic}
      title={labels.navAssistant}
      description={{
        ne: "लेखेर सोध्ने सहायक फेज ६ मा र बोलेर सोध्ने फेज ७ मा आउँछ।",
        en: "The text assistant arrives in Phase 6 and voice in Phase 7.",
      }}
    />
  );
}
