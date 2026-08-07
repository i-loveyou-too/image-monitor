import { Suspense } from "react";
import ProductDetailClient from "./ProductDetailClient";
import { BlockSkeleton } from "@/components/ui/LoadingState";

export default function ProductDetailPage() {
  return (
    <Suspense
      fallback={
        <div className="flex flex-col gap-4">
          <BlockSkeleton className="h-8 w-64" />
          <BlockSkeleton className="h-40 w-full" />
          <BlockSkeleton className="h-64 w-full" />
        </div>
      }
    >
      <ProductDetailClient />
    </Suspense>
  );
}
