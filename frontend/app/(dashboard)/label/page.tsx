import type { Metadata } from "next";
import { LabelHome } from "@/components/label/LabelHome";

export const metadata: Metadata = { title: "Label" };

export default function LabelPage() {
  return <LabelHome />;
}
