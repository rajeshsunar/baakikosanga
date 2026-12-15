import type { Metadata, Viewport } from "next";
import { Hind, Inter } from "next/font/google";
import { ServiceWorker } from "@/components/pwa/ServiceWorker";
import "./globals.css";

// Self-hosted by next/font at build time — no browser requests to Google.
// Inter is loaded WITHOUT a Devanagari subset (it has none), so Devanagari
// characters fall through to Hind in the --font-sans stack.
const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const hind = Hind({
  weight: ["400", "500", "700"],
  subsets: ["devanagari", "latin"],
  variable: "--font-hind",
  display: "swap",
});

export const metadata: Metadata = {
  title: "बाँकीकोसँग — Baaki Ko Sanga",
  description: "हर-हिसाब को साथी — simple business management for shops in Nepal",
  applicationName: "बाँकीकोसँग",
  appleWebApp: { capable: true, title: "बाँकीकोसँग", statusBarStyle: "default" },
  icons: { apple: "/icons/apple-icon-180.png" },
};

export const viewport: Viewport = {
  themeColor: "#a36361",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ne" className={`${inter.variable} ${hind.variable} h-full antialiased`}>
      <body className="min-h-full">
        {children}
        <ServiceWorker />
      </body>
    </html>
  );
}
