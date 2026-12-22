import type { Metadata } from "next";
import { HomePageView } from "@/components/home/HomePageView";

export const metadata: Metadata = { title: "Home" };

export default function HomePage() {
  return <HomePageView />;
}
