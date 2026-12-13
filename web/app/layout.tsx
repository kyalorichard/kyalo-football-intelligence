import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Kyalo Football Intelligence",
  description: "AI-powered football predictions, match intelligence and performance analytics."
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
