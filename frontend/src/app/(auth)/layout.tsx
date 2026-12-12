import { LanguageToggle } from "@/components/ui/LanguageToggle";
import { labels } from "@/i18n/labels";

/** Simple centred layout for signed-out pages and onboarding. */
export default function AuthLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="mx-auto flex min-h-dvh max-w-md flex-col px-5 py-8">
      <div className="mb-4 flex justify-end">
        <LanguageToggle />
      </div>
      <header className="mb-8 text-center">
        <p className="text-[2.5rem] leading-tight font-bold" lang="ne">
          <span className="text-terracotta-500">बाँकी</span>
          <span className="text-sage-500">कोसँग</span>
        </p>
        <p className="text-body" lang="ne">
          <span className="text-sage-500">हर-हिसाब</span>{" "}
          <span className="text-terracotta-700">को साथी</span>
        </p>
        <p className="sr-only">{labels.appName.en}</p>
      </header>
      <main className="flex-1">{children}</main>
    </div>
  );
}
