// The client of the REST API: one function per route, the session token, errors as ApiError. Types: api-types.ts.
"use client";

import { AWS_CONFIG } from "./config";
import { retryRead } from "./retry";
import { dashboardQuery, type DashboardQuery } from "./dashboard-query";
import { modelPagePath, modelPhotosPath, type PhotosQuery } from "./model-page";
import type { ExportKind, ExportRange } from "./export-ui";
import type {
  ApiAuditListResponse,
  ApiCorrectionResponse,
  ApiEventPhotos,
  ApiExportLink,
  ApiKpiResponse,
  ApiLabelHome,
  ApiLabellers,
  ApiModelHealthItem,
  ApiModelPage,
  ApiModelPhotos,
  ApiModelSummary,
  ApiModelVersions,
  ApiProductDetail,
  ApiProductsResponse,
  ApiShelfEventsResponse,
  ApiShelfPlan,
  ApiSkipped,
  ApiStoresResponse,
  ApiStudioFrame,
  ApiStudioSave,
  ApiStudioSaved,
  ApiTrendsResponse,
  ApiVersionRequest,
  AuditStatus,
  ShelfVerdict,
  TrendMetric,
  VersionAction,
} from "./api-types";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export type * from "./api-types";

export type TokenGetter = (forceRefresh?: boolean) => Promise<string | null>;

async function requestWithAuth(
  path: string,
  getIdToken: TokenGetter,
  init: RequestInit = {},
  expectText = false
): Promise<unknown> {
  const isRead = !init.method || init.method.toUpperCase() === "GET";
  const execute = async (forceRefresh: boolean) => {
    const token = await getIdToken(forceRefresh);
    const headers = new Headers(init.headers);
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
    if (init.body && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    const ask = () =>
      fetch(`${AWS_CONFIG.apiBaseUrl}${path}`, {
        ...init,
        headers,
      });
    // reads are tried again when Lambda is busy (lib/retry.ts); writes are sent once. The token is asked for once:
    // without a connection each ask waits for the library.
    return isRead ? retryRead(ask) : ask();
  };

  let res = await execute(false);
  if (res.status === 401) {
    res = await execute(true);
  }

  if (!res.ok) {
    let code = `HTTP_${res.status}`;
    let message = `Request failed (${res.status})`;
    try {
      const errBody = (await res.json()) as {
        error?: string;
        message?: string;
      };
      if (errBody.error) code = errBody.error;
      if (errBody.message) message = errBody.message;
    } catch {
      // ignore non-json error body
    }
    throw new ApiError(res.status, code, message);
  }

  return expectText ? res.text() : res.json();
}

export function createApiClient(getIdToken: TokenGetter) {
  return {
    getProducts: (params?: {
      q?: string;
      category?: string;
      status?: string;
      sort?: string;
    }) => {
      const sp = new URLSearchParams();
      if (params?.q) sp.set("q", params.q);
      if (params?.category) sp.set("category", params.category);
      if (params?.status) sp.set("status", params.status);
      if (params?.sort) sp.set("sort", params.sort);
      const qs = sp.toString();
      return requestWithAuth(
        `/products${qs ? `?${qs}` : ""}`,
        getIdToken
      ) as Promise<ApiProductsResponse>;
    },

    getProductDetail: (skuId: string) =>
      requestWithAuth(
        `/products/${encodeURIComponent(skuId)}`,
        getIdToken
      ) as Promise<ApiProductDetail>,

    getStores: () =>
      requestWithAuth("/stores", getIdToken) as Promise<ApiStoresResponse>,

    /** confirm: the reading is right. correct: it is another product, another number, or not there. unsure and
     * not_ours only take it off the list. 409 READING_REPLACED: a newer reading of the product waits in its place. */
    submitCorrection: (payload: {
      store_id: string;
      queue_key?: string;
      reading_id?: string;
      capture_id?: string;
      sku_id: string;
      corrected_sku_id?: string;
      corrected_unit_count?: number;
      discrepancy_category?: string;
      action?: "correct" | "confirm" | "unsure" | "not_ours";
    }) =>
      requestWithAuth("/corrections", getIdToken, {
        method: "POST",
        body: JSON.stringify(payload),
      }) as Promise<ApiCorrectionResponse>,

    importSkuMaster: (items: Record<string, unknown>[]) =>
      requestWithAuth("/imports/sku-master", getIdToken, {
        method: "POST",
        body: JSON.stringify({ items }),
      }) as Promise<{ imported: number }>,

    importStoreList: (items: Record<string, unknown>[]) =>
      requestWithAuth("/imports/store-list", getIdToken, {
        method: "POST",
        body: JSON.stringify({ items }),
      }) as Promise<{ imported: number }>,

    getKpi: (p: DashboardQuery = {}) =>
      requestWithAuth(`/kpi${dashboardQuery(p)}`, getIdToken) as Promise<ApiKpiResponse>,

    getTrends: (metric: TrendMetric, p: DashboardQuery = {}) =>
      requestWithAuth(`/reports/trends${dashboardQuery({ ...p, metric })}`, getIdToken) as Promise<ApiTrendsResponse>,

    getShelfEvents: (p: DashboardQuery = {}) =>
      requestWithAuth(`/shelf-events${dashboardQuery(p)}`, getIdToken) as Promise<ApiShelfEventsResponse>,

    getShelfEventPhotos: (storeId: string, eventKey: string) =>
      requestWithAuth(
        `/shelf-events/photos?store_id=${encodeURIComponent(storeId)}&event_key=${encodeURIComponent(eventKey)}`,
        getIdToken
      ) as Promise<ApiEventPhotos>,

    // The event key goes in the body: it holds spaces and "&".
    saveShelfEventVerdict: (storeId: string, eventKey: string, verdict: ShelfVerdict) =>
      requestWithAuth("/shelf-events/verdict", getIdToken, {
        method: "PUT",
        body: JSON.stringify({ store_id: storeId, event_key: eventKey, verdict }),
      }) as Promise<{ event_key: string; verdict: ShelfVerdict }>,

    getShelfPlan: (storeId: string) =>
      requestWithAuth(`/stores/${encodeURIComponent(storeId)}/shelf-plan`, getIdToken) as Promise<ApiShelfPlan>,

    saveShelfPlan: (storeId: string, body: { open_time: string; close_time: string; expected_skus?: string[] }) =>
      requestWithAuth(`/stores/${encodeURIComponent(storeId)}/shelf-plan`, getIdToken, {
        method: "PUT",
        body: JSON.stringify(body),
      }) as Promise<ApiShelfPlan>,

    // The backend writes the file and answers with a link: an answer over 6 MB cannot come back directly.
    exportCsvLink: (kind: ExportKind, range: ExportRange) =>
      requestWithAuth(
        `/exports/${kind}.csv?from=${encodeURIComponent(range.from)}&to=${encodeURIComponent(range.to)}&link=1`,
        getIdToken
      ) as Promise<ApiExportLink>,

    // oldRule: only the done scoring frames labelled under an older rule, for "Relabel"
    listAudits: (status?: AuditStatus, days = 7, options: { oldRule?: boolean } = {}) => {
      const sp = new URLSearchParams({ days: String(days) });
      if (status) sp.set("status", status);
      if (options.oldRule) sp.set("old_rule", "1");
      return requestWithAuth(`/model/audits?${sp.toString()}`, getIdToken) as Promise<ApiAuditListResponse>;
    },

    getStudioFrame: (auditId: string) =>
      requestWithAuth(`/label/frames/${encodeURIComponent(auditId)}`, getIdToken) as Promise<ApiStudioFrame>,

    // a failed save throws ApiError (status 400 INVALID_ANSWERS, 404, 409 ...): catch it and read `status` and `code`
    saveStudioFrame: (auditId: string, body: ApiStudioSave) =>
      requestWithAuth(`/label/frames/${encodeURIComponent(auditId)}`, getIdToken, {
        method: "PUT",
        body: JSON.stringify(body),
      }) as Promise<ApiStudioSaved>,

    getLabelHome: (cameraId?: string) =>
      requestWithAuth(
        `/label/home${cameraId ? `?camera_id=${encodeURIComponent(cameraId)}` : ""}`,
        getIdToken
      ) as Promise<ApiLabelHome>,

    skipAudit: (auditId: string, reason: string, note?: string) =>
      requestWithAuth(`/model/audits/${encodeURIComponent(auditId)}/skip`, getIdToken, {
        method: "POST",
        body: JSON.stringify({ reason, note: note ?? "" }),
      }) as Promise<ApiSkipped>,

    getModelSummary: (days: number, modelVersion?: string) => {
      const sp = new URLSearchParams({ days: String(days) });
      if (modelVersion && modelVersion !== "all") sp.set("model_version", modelVersion);
      return requestWithAuth(`/model/summary?${sp.toString()}`, getIdToken) as Promise<ApiModelSummary>;
    },

    getModelVersions: () => requestWithAuth("/model/versions", getIdToken) as Promise<ApiModelVersions>,
    getModelPage: (cameraId?: string) => requestWithAuth(modelPagePath(cameraId), getIdToken) as Promise<ApiModelPage>,
    getModelPhotos: (query: PhotosQuery) => requestWithAuth(modelPhotosPath(query), getIdToken) as Promise<ApiModelPhotos>,

    // team admin only; the counting machine carries the request out and answers in state.last_result
    requestModelVersion: (body: { camera_id: string; action: VersionAction; version_id?: string }) =>
      requestWithAuth("/model/versions/request", getIdToken, {
        method: "POST",
        body: JSON.stringify(body),
      }) as Promise<{ request: ApiVersionRequest }>,

    getModelHealth: (days: number) =>
      requestWithAuth(`/model/health?days=${days}`, getIdToken) as Promise<{ items: ApiModelHealthItem[] }>,


    /** Team admins only: the backend answers 403 to anyone else. */
    getLabellers: () => requestWithAuth("/model/labellers", getIdToken) as Promise<ApiLabellers>,

    /** Team admins only: vouch for a labelled frame's answers, or take that back. */
    setAnswerKey: (auditId: string, on: boolean) =>
      requestWithAuth(`/model/audits/${encodeURIComponent(auditId)}/answer-key`, getIdToken, {
        method: "PUT",
        body: JSON.stringify({ on }),
      }) as Promise<{ audit_id: string; answer_key: boolean }>,
  };
}
