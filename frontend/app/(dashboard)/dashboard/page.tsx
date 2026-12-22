import type { Metadata } from "next";
import { ReportsDashboard } from "@/components/reports/ReportsDashboard";

export const metadata: Metadata = { title: "Dashboard" };

export default function DashboardPage() {
  return <ReportsDashboard />;
}
