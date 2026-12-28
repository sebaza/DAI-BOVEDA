import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = { title: "Termómetro Institucional · Bóveda DAI" };

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
