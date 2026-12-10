import type { Metadata } from "next";
import { Geist_Mono } from "next/font/google";
import "./globals.css";
import { TooltipProvider } from "@/components/ui/tooltip";
import { Suspense } from "react";
import { Shell } from "@/components/shell";

const mono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Funnel Doctor",
  description: "MQL pipeline monitor",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${mono.variable} h-full antialiased`}>
      <body className="min-h-full font-mono">
        <TooltipProvider>
          <Suspense fallback={null}>
            <Shell>{children}</Shell>
          </Suspense>
        </TooltipProvider>
      </body>
    </html>
  );
}
