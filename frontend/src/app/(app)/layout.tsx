import { SessionProvider } from "@/components/auth/SessionProvider";
import { AppHeader } from "@/components/layout/AppHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { OfflineBanner } from "@/components/pwa/OfflineBanner";

/** Shell for the signed-in app: header, scrollable content, bottom navigation. */
export default function AppLayout({ children }: LayoutProps<"/">) {
  return (
    <SessionProvider requireBusiness>
      <div className="mx-auto flex min-h-dvh max-w-lg flex-col">
        <OfflineBanner />
        <AppHeader />
        <main className="flex-1 px-4 pt-4 pb-32">{children}</main>
        <BottomNav />
      </div>
    </SessionProvider>
  );
}
