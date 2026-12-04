import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "Zimfiscit | Fiscal operations",
    template: "%s | Zimfiscit",
  },
  description:
    "A business workspace for fiscal device operations and receipts.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
