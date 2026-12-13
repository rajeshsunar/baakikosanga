import type { Translate } from "@/i18n/language";
import type { Label } from "@/i18n/labels";
import { ApiError } from "@/lib/api";

/** The API's messages are English only; these say the bill errors in either language. */
const messages: Record<string, Label> = {
  pan_required: {
    ne: "बिल बनाउन पहिले सेटिङमा व्यवसायको प्यान नं. थप्नुहोस्।",
    en: "Add your business PAN in Settings before issuing bills.",
  },
  already_billed: { ne: "यो बिक्रीको बिल पहिल्यै बनिसकेको छ।", en: "This sale already has a bill." },
  transaction_voided: { ne: "रद्द गरिएको बिक्रीको बिल बन्दैन।", en: "A voided sale can't be billed." },
  already_cancelled: { ne: "यो बिल पहिल्यै रद्द भइसकेको छ।", en: "This bill is already cancelled." },
  bill_not_found: { ne: "बिल भेटिएन।", en: "Bill not found." },
  pdf_unavailable: {
    ne: "यो सर्भरमा PDF बनाउने व्यवस्था अझै छैन।",
    en: "PDF printing isn't set up on this server yet.",
  },
  forbidden: { ne: "यो मालिकले मात्र गर्न मिल्छ।", en: "Only the owner can do this." },
};

export function billErrorMessage(caught: unknown, t: Translate): string {
  if (caught instanceof ApiError && caught.code && messages[caught.code]) return t(messages[caught.code]);
  return caught instanceof Error ? caught.message : String(caught);
}
