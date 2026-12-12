import { BookOpen } from "lucide-react";
import { EmptyState } from "@/components/ui/EmptyState";
import { labels } from "@/i18n/labels";

export default function Page() {
  return <EmptyState icon={BookOpen} title={labels.navHisab} description="Sales, purchases, income and expenses arrive in Phase 4." />;
}
