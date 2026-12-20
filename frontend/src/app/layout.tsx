import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Andaaz Se · Team ColdStart",
  description:
    "Turn Nani's spoken winter recipes into structured, beginner-friendly step-by-step guides. Powered by AWS Strands Agents.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="font-sans antialiased selection:bg-amber-200 selection:text-stone-900">
        {children}
      </body>
    </html>
  );
}
