import type { Metadata } from "next";
import { ModelQualityView } from "@/components/model/ModelQualityView";

export const metadata: Metadata = { title: "Model" };

export default function ModelPage() {
  return <ModelQualityView />;
}
