import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono, Newsreader, IBM_Plex_Mono, VT323 } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

// Opening band type pair: a book serif with true italics, and a plain mono
const newsreader = Newsreader({ variable: "--font-serif", subsets: ["latin"], weight: ["300", "400"], style: ["normal", "italic"] });
const plexMono = IBM_Plex_Mono({ variable: "--font-plex", subsets: ["latin"], weight: ["400"] });

// Terminal pixel mono for the opening statements (like the poster reference)
const pixel = VT323({ variable: "--font-pixel", subsets: ["latin"], weight: "400" });

export const metadata: Metadata = {
  title: "Autopsy",
  description: "Advanced Data Science & AI Forensic Agent for dying cryptocurrencies.",
};

// fit edge to edge on notched phones (the bottom island reads the safe area); browser chrome in the page ink
export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#0e1310",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} ${newsreader.variable} ${plexMono.variable} ${pixel.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
