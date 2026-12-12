import { ReceiptText } from "lucide-react";
import { EmptyState } from "@/components/ui/EmptyState";
import { labels } from "@/i18n/labels";

export default function Page() {
  return <EmptyState icon={ReceiptText} title={labels.navBills} description="PAN bill creation, PDF download and printing arrive in Phase 5." />;
}
