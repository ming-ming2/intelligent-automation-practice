import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "ChainGuard AI · Investigation Workspace",
  description:
    "근거를 연결하고, 조사를 완성하다. Agentic RAG 기반 의심거래 사전 조사 데모.",
};
export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}
