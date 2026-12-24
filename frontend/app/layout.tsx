import type { Metadata } from "next";
import { Mona_Sans } from "next/font/google";
import { AuthProvider } from "@/lib/auth";
import { THEME_INIT_SCRIPT } from "@/lib/theme";
import { ThemeProvider } from "@/lib/theme-provider";
import "./globals.css";

// wdth: page titles are set wide. The subsets named here are loaded with the page: product names are Vietnamese.
const monaSans = Mona_Sans({
  variable: "--font-mona-sans",
  subsets: ["latin", "vietnamese"],
  axes: ["wdth"],
});

export const metadata: Metadata = {
  title: { template: "%s · Project A", default: "Project A" },
  description: "Which products are on a shop's shelf, read through a camera.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // The first-paint script may add `.dark` before React starts: the DOM wins on that attribute.
    <html lang="en" className={`${monaSans.variable} h-full antialiased`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="min-h-full font-sans antialiased">
        <ThemeProvider>
          <AuthProvider>{children}</AuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
