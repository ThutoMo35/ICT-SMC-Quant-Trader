import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ICT-SMC Quant Trader",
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
