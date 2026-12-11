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
    <html lang="en" suppressHydrationWarning className={`${mono.variable} h-full antialiased`}>
      <head>
        <script dangerouslySetInnerHTML={{ __html: `document.documentElement.dataset.sb=/sidebar_state=false/.test(document.cookie)?"0":"1"` }} />
      </head>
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
