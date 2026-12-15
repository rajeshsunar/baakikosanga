import type { MetadataRoute } from "next";

/** Makes the app installable ("Add to Home screen") — Phase 8. */
export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: "बाँकीकोसँग — Baaki Ko Sanga",
    short_name: "बाँकीकोसँग",
    description: "हर-हिसाब को साथी — stock, sales, expenses and bills for small shops in Nepal",
    lang: "ne",
    dir: "ltr",
    start_url: "/dashboard",
    scope: "/",
    display: "standalone",
    orientation: "portrait",
    theme_color: "#a36361",
    background_color: "#fbf8f4",
    categories: ["business", "finance", "productivity"],
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icons/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
