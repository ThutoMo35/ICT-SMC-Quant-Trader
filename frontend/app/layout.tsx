import type { Metadata } from "next";
import "./globals.css";
import {PAGE_TITLE} from "@/lib/branding";

export const metadata: Metadata = {
  title: PAGE_TITLE,
  description:
    "Read-only quantitative trading intelligence dashboard.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
