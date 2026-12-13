import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Kyalo Football Intelligence | Football Analytics & Match Predictions",
  description: "Explore football fixtures, statistical match predictions, probability-led markets and transparent model performance with Kyalo Football Intelligence."
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
