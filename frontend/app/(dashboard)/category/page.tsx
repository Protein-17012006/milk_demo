import type { Metadata } from "next";
import { CategoryProductsView } from "@/components/category/CategoryProductsView";

export const metadata: Metadata = { title: "Category" };

export default function CategoryPage() {
  return <CategoryProductsView />;
}
