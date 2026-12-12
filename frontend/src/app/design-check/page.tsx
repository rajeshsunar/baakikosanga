import { formatNPR, formatQuantity } from "@/lib/money";
import { BackendStatus } from "./BackendStatus";

/**
 * Developer page for Phase 1 exit checks (docs/04-roadmap-and-risks.md):
 * fonts, mixed-script rendering, tabular numerals, palette, backend link.
 * Remove or protect before production (Phase 8).
 */

// SAMPLE DATA — illustrative values for checking alignment only.
const sampleAmounts = ["60", "1250.5", "123456", "9", "10000000"];

const swatches = [
  ["terracotta-500", "bg-terracotta-500 text-white"],
  ["terracotta-700", "bg-terracotta-700 text-white"],
  ["sage-500", "bg-sage-500 text-white"],
  ["sage-300", "bg-sage-300 text-ink"],
  ["mint-300", "bg-mint-300 text-ink"],
  ["yellow-300", "bg-yellow-300 text-ink"],
  ["peach-300", "bg-peach-300 text-ink"],
  ["rose-300", "bg-rose-300 text-ink"],
  ["canvas", "bg-canvas text-ink border border-sage-300"],
  ["error-600", "bg-error-600 text-white"],
] as const;

export default function DesignCheckPage() {
  return (
    <main className="mx-auto flex max-w-lg flex-col gap-6 p-4">
      <h1 className="text-title">Design check · Phase 1</h1>

      <section className="rounded-card bg-surface p-4">
        <h2 className="text-heading">Backend</h2>
        <BackendStatus />
      </section>

      <section className="rounded-card bg-surface p-4">
        <h2 className="text-heading">Wordmark (Hind 700)</h2>
        <p className="text-[3rem] leading-tight font-bold" lang="ne">
          <span className="text-terracotta-500">बाँकी</span>
          <span className="text-sage-500">कोसँग</span>
        </p>
        <p className="text-body-lg" lang="ne">
          <span className="text-sage-500">हर-हिसाब</span>{" "}
          <span className="text-terracotta-500">को साथी</span>
        </p>
      </section>

      <section className="flex flex-col gap-2 rounded-card bg-surface p-4">
        <h2 className="text-heading">Mixed script (Inter + Hind)</h2>
        <p>आज 5 ota Coke बेचियो — Wai Wai ko 2 packet</p>
        <p lang="ne">श्री · क्ष · द्ध · त्र · ज्ञ · हृ · बाँकीकोसँग</p>
        <p>The quick brown fox — Hind 400 body / Inter 400 body</p>
        <h3 className="text-heading">शीर्षक Heading 500</h3>
      </section>

      <section className="rounded-card bg-surface p-4">
        <h2 className="text-heading">Tabular amounts (sample data)</h2>
        <ul className="mt-2 flex flex-col items-end">
          {sampleAmounts.map((amount) => (
            <li key={amount} className="tabular">
              {formatNPR(amount)}
            </li>
          ))}
        </ul>
        <p className="mt-2 text-caption text-ink-muted">
          Quantities: {formatQuantity("5.000")} pcs · {formatQuantity("2.500")} kg
        </p>
      </section>

      <section className="rounded-card bg-surface p-4">
        <h2 className="text-heading">Palette</h2>
        <ul className="mt-2 grid grid-cols-2 gap-2">
          {swatches.map(([name, className]) => (
            <li key={name} className={`rounded-control p-3 text-caption ${className}`}>
              {name}
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
