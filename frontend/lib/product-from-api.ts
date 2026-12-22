import { type ApiProduct } from "@/lib/api";
import { productThumbnail } from "@/lib/product-thumbnail";
import { MILK_FLAG_THRESHOLD, NO_BARCODE, type SkuProduct } from "@/lib/products-ui";
import { categoryOf } from "@/lib/category-ui";

export function statusOf(isFlagged: boolean, confidence: number): SkuProduct["status"] {
  if (!isFlagged) return "Not flagged";
  return confidence < MILK_FLAG_THRESHOLD ? "Low Confidence" : "Needs Review";
}

export function flagReasonOf(isFlagged: boolean, reason: string): string {
  if (!isFlagged) return "";
  return reason === "Unrecognized" ? "Unrecognized" : "Low Confidence";
}

/** One product of GET /products as a row of the Products page. */
export function mapApiProductToSkuProduct(p: ApiProduct): SkuProduct {
  // The SKU Master's own category, so a product of a new category is listed under it (none: "Other")
  const primaryCategory = categoryOf(p.category);

  const isFlagged = p.is_flagged ?? false;
  const confidence = p.confidence_score ?? 0;
  const status = statusOf(isFlagged, confidence);

  return {
    id: p.sku_id,
    name: p.sku_name,
    modelAlias: p.model_alias || p.sku_id,
    thumbnail: productThumbnail(p.image_url),
    categories: [primaryCategory, p.subcategory || p.brand || "SKU"].filter(
      Boolean
    ),
    primaryCategory,
    brand: p.brand,
    subcategory: p.subcategory,
    packType: p.pack_type || "Carton",
    packSize: p.pack_size || "—",
    skuCode: p.model_alias || p.sku_id,
    barcode: p.barcode || NO_BARCODE,
    brandManufacturer: p.manufacturer || p.brand || "Unassigned",
    categoryPath: [primaryCategory, p.subcategory]
      .filter(Boolean)
      .join(" / "),
    onShelfStock: p.unit_count,
    confidence,
    storesAvailable: p.stores_available,
    storesTotal: p.stores_total,
    storeRegion: "DEMO-S01",
    status,
    detailFetchedAt: null,
    cvOutput: {
      reading_id: p.capture_id ? `RD-${p.capture_id}` : "—",
      capture_id: p.capture_id || "—",
      store_id: "DEMO-S01",
      camera_id: "CAM-S01-A",
      capture_timestamp: p.capture_timestamp || "—",
      capture_source: "CCTV",
      image_filename: p.capture_id ? `${p.capture_id}.jpg` : "—",
      sku_id: p.sku_id,
      sku_name: p.sku_name,
      unit_count: p.unit_count,
      confidence_score: confidence,
      detection_method: "Visual",
      bounding_box: [],
      is_flagged: isFlagged,
      flag_reason: flagReasonOf(isFlagged, p.flag_reason ?? ""),
      processing_time_ms: p.processing_time_ms || 0,
      image_key: "",
      frame_w: 2560,
      frame_h: 1440,
      faces_blurred: 0,
      pipeline: "long",
      frame_url: null,
    },
    audit: {
      accuracy: null,
      expectedLabel: p.sku_id,
      mismatchType: "None",
      reviewedAt: null,
    },
    reliability: p.reliability,
    inShelfPlan: p.in_shelf_plan === true,
    notInView: p.stock_status === "NOT_IN_VIEW",
    notInViewInfo:
      p.stock_status === "NOT_IN_VIEW" && p.not_in_view ? { since: p.not_in_view.since } : undefined,
  };
}
