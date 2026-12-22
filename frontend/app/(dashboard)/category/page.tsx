import type { Metadata } from "next";
import { Suspense } from "react";
import { CategoryView } from "@/components/category/CategoryView";

export const metadata: Metadata = { title: "Category" };

export default function CategoryPage() {
  return <Suspense><CategoryView /></Suspense>; // the address is read in the browser
}
