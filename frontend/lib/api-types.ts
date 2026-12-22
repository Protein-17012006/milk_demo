/** The shapes of the API's answers and requests (backend/api; backend/openapi.yaml). Types only: the calls are in api.ts. */

export type ReliabilityBadge = "high" | "medium" | "low" | "insufficient";

/** How far one SKU can be trusted, from the labelled scoring frames of the last 14 days. */
export interface ApiReliability {
  badge: ReliabilityBadge;
  named_right: number | null; // boxes named this SKU and right / boxes named this SKU
  found_right: number | null; // boxes named this SKU and right / true cans of it
  true_units: number; // true cans of it in the frames that had one
  frames: number; // frames with a true can
  confused_as: string | null; // product name the model most often gave its true cans
}

export interface ApiProduct {
  sku_id: string;
  sku_name: string;
  sku_name_en: string | null;
  model_alias?: string; // the team's, like every field marked so below: a viewer's answer leaves it out
  brand: string | null;
  manufacturer: string | null;
  category: string | null;
  subcategory: string | null;
  pack_type: string | null;
  pack_size: string | null;
  barcode: string | null;
  image_url: string | null;
  in_sku_master: boolean;
  unit_count: number; // steadied: the middle of the last three readings
  confidence_score?: number; // the team's
  is_flagged?: boolean; // the team's
  flag_reason?: string; // the team's
  stores_available: number;
  stores_total: number;
  capture_id?: string | null; // the team's
  capture_timestamp: string | null;
  processing_time_ms?: number; // the team's
  reliability?: ApiReliability; // older backends leave it out
  // On the saved shelf plan of a store, or on the suggested one; and how its stock stands by the shelf rule
  // (0 out, 1-2 low). null off the plan. Older backends leave both out.
  in_shelf_plan?: boolean;
  stock_status?: "OOS" | "LOW" | "IN_STOCK" | "NOT_IN_VIEW" | null;
  // Set with NOT_IN_VIEW: the place was not in the camera's view since `since`; unit_count is then the last
  // reading (last_units, at last_at; both null when there was none) and is not today's stock. ISO, UTC+7.
  not_in_view?: { since: string; last_units: number | null; last_at: string | null } | null;
}

export interface ApiProductsResponse {
  items: ApiProduct[];
  total: number;
  unrecognized_units: number;
  stores_total: number;
  flag_threshold: number;
  displays?: ApiDisplayStatus[]; // one per camera; older backends leave it out
  as_of?: string | null; // the newest capture time among the stock rows (ISO, UTC+7)
  frames?: ApiShelfFrame[]; // per camera, the frame the numbers were read from
}

/** The newest capture of one camera: a signed link (15 minutes) to its face-blurred frame, null when none was
 * stored, and the boxes of each product counted in it, as [x, y, width, height] in frame pixels. */
export interface ApiShelfFrame {
  store_id: string | null;
  camera_id: string;
  capture_id?: string; // the team's
  capture_timestamp: string | null;
  frame_presigned_url: string | null;
  faces_blurred: number;
  products: { sku_id: string; sku_name: string; boxes: [number, number, number, number][] }[];
}

/** Whether a camera sees the display cabinet. `since` is when the current state began (ISO, UTC+7). */
export interface ApiDisplayStatus {
  camera_id: string;
  store_id: string;
  visible: boolean;
  since: string | null;
  last_visible_at: string | null;
  // the camera's newest photo, and its store's opening hours ("06:00"); a backend before 23/12/2026 leaves them out
  updated_at?: string | null;
  open_time?: string | null;
  close_time?: string | null;
}

/** GET /products/{sku}: one product and its newest reading. A viewer gets the first group of cv_output and no
 * validation; the rest is the team's. */
export interface ApiProductDetail {
  sku_id: string;
  in_sku_master: boolean;
  product_information: {
    sku_id: string;
    sku_name_vi?: string | null;
    brand?: string | null;
    manufacturer?: string | null;
    category?: string | null;
    subcategory?: string | null;
    pack_type?: string | null;
    pack_size?: string | null;
    barcode?: string | null;
    image_url?: string | null;
  };
  cv_output: {
    store_id: string | null;
    camera_id: string | null;
    capture_timestamp: string | null;
    frame_presigned_url: string | null;
    unit_count: number; // what this one photo shows; the list's number is steadied over three
    smoothed_count: number;
    bounding_box: [number, number, number, number][];
    faces_blurred: number;
    reading_id?: string | null;
    capture_id?: string | null;
    capture_source?: string;
    image_filename?: string | null;
    image_key?: string | null;
    confidence_score?: number;
    detection_method?: "Visual";
    is_flagged?: boolean;
    flag_reason?: string;
    processing_time_ms?: number;
  };
  validation?: ApiValidation;
}

/** What a person said about the very reading on the card; answer is null while nobody has. A backend before
 * 23/12/2026 leaves out the last four fields and speaks of any old correction of the product. */
export interface ApiValidation {
  result: string;
  status: string | null;
  expected_label: string; // the product it should have been, when the answer is "wrong"
  mismatch_type: string;
  reviewed_at: string | null;
  accuracy: number | null;
  reading_id?: string | null;
  answer?: ReadingAnswer | null;
  corrected_unit_count?: number | null;
  label_request?: string | null; // "queued": the photo is on the Label page
}

export type ReadingAnswer = "right" | "wrong" | "unsure" | "not_ours";

export interface ApiStore {
  store_id: string;
  store_name: string;
  district?: string;
  address?: string;
  camera_id?: string;
  status?: string;
  categories_in_view?: string[];
  last_capture_timestamp: string | null;
  has_recent_capture: boolean;
  // opening hours of the shelf plan ("06:00"); absent until an administrator saves them
  open_time?: string | null;
  close_time?: string | null;
}

export interface ApiStoresResponse {
  items: ApiStore[];
  total: number;
  active_monitored: number;
}

export interface ApiReviewQueueItem {
  store_id: string;
  queue_key: string;
  reading_id: string;
  capture_id: string;
  camera_id: string;
  capture_timestamp: string;
  sku_id: string;
  sku_name: string | null;
  model_alias?: string;
  unit_count: number;
  confidence_score: number;
  flag_reason: string;
  bounding_box: [number, number, number, number][];
  frame_presigned_url: string | null;
  status: string;
  updated_at?: string;
  reviewed_by?: string;
  reviewed_at?: string;
}

export interface ApiReviewQueueResponse {
  items: ApiReviewQueueItem[];
  total: number;
}

export interface ApiKpiResponse {
  active_stores_monitored: number;
  total_stores: number;
  total_on_shelf_units: number;
  unrecognized_units: number;
  avg_processing_time_ms: number;
  top_50_scope_note: string;
  captures_count: number;
  flag_threshold: number;
  // Shelf numbers for the Dashboard filters (spec 2026-11-24): null with blocked_reason when the data cannot say
  days?: number;
  osa?: { value: number | null; previous: number | null; blocked_reason: BlockedReason | null };
  restock_rate?: {
    units_per_day: number | null;
    previous_units_per_day: number | null;
    change_pct: number | null;
    measured_days?: number; // days of the period that have a counted check; older backends leave it out
    blocked_reason: BlockedReason | null;
  };
  // one per camera of the chosen stores: whether it sees the display now (older backends leave it out)
  displays?: ApiDisplayStatus[];
  oos_now?: { count: number | null; as_of: string | null; blocked_reason: BlockedReason | null };
  // Hours of the period: measured, open, and open hours in which the camera could not see the display.
  // null when the store has no opening hours (an older backend leaves the field out).
  coverage?: ApiCoverage | null;
  // How often confirmed alerts were right; value is null (blocked_reason "few_verified") below 10 confirmed events.
  alert_accuracy?: ApiAlertAccuracy;
  // The period's own two figures: times a product ran out, and units on the shelf per reading. null when nothing was
  // counted; a backend before 23/12/2026 leaves period out.
  period?: { oos_started: number | null; avg_units: number | null };
  top_50_sku_accuracy?: {
    value: number | null;
    n_frames: number;
    scope_note: string;
    blocked_reason: BlockedReason | null;
  };
}

export type ShelfVerdict = "right" | "wrong" | "unsure";

export interface ApiAlertAccuracy {
  value: number | null;
  n: number; // right + wrong
  unsure: number;
  by_type?: Record<string, Record<ShelfVerdict, number>>;
  blocked_reason: "few_verified" | null;
}

/** A CSV export written to storage: `url` downloads it for `expires_in` seconds. rows does not count the header. */
export interface ApiExportLink {
  url: string;
  filename: string;
  rows: number;
  bytes: number;
  from: string | null;
  to: string | null;
  expires_in: number;
}

/** Links (valid 15 minutes) to the two photos of a shelf event; null for a photo that was not kept. */
export interface ApiEventPhotos {
  before_url: string | null;
  after_url: string | null;
  // The event's product in each photo, as [x, y, width, height] in frame pixels; [] when it is not in view.
  // Events written before boxes were kept, and older backends, have none.
  before_boxes?: [number, number, number, number][];
  after_boxes?: [number, number, number, number][];
}

export interface ApiCoverage {
  measured_hours: number;
  open_hours: number;
  display_away_hours: number;
}

export type BlockedReason = "no_hours" | "no_expected" | "no_checks" | "no_previous" | "no_labels";
export type ShelfEventType = "OOS" | "LOW_STOCK" | "DEPLETED" | "RESTOCKED";
export type TrendMetric = "total_stock" | "oos" | "accuracy" | "restock_volume" | "osa";

/** One shelf event; `at` is the 5-minute bucket YYYYMMDD-HHMM (UTC+7) where the change began. */
export interface ApiShelfEvent {
  event_key: string;
  store_id: string;
  store_name: string;
  sku_id: string;
  sku_name: string;
  type: ShelfEventType;
  at: string;
  delta: number;
  level_before: number;
  level_after: number;
  duration_min?: number | null; // left out when empty: only a RESTOCKED that ended an out-of-stock has it
  // Set when the shelf was not seen for a while before this change: buckets of the last measured check before the
  // gap and of the first one after it.
  after_gap?: boolean;
  gap_from?: string;
  gap_to?: string;
  verdict?: ShelfVerdict; // what the team confirmed, once someone has
  badge?: ReliabilityBadge; // reliability of the SKU; older backends leave it out
  uncertain?: true; // set when the badge is "low"
}

export interface ApiShelfEventsResponse {
  items: ApiShelfEvent[];
  next_cursor: string | null;
}

/** t is YYYY-MM-DD, or YYYYMMDD-HH when the period is today. */
export interface ApiTrendPoint {
  t: string;
  value: number | null;
  unmeasured_hours?: number | null; // hours of this point in which the display was out of view
}

export interface ApiTrendsResponse {
  metric: TrendMetric;
  days: number;
  points: ApiTrendPoint[];
}

export interface ApiShelfPlan {
  store_id: string;
  open_time: string | null;
  close_time: string | null;
  expected_skus: string[];
  source: "saved" | "suggested";
  suggested: { sku_id: string; last_seen: string }[];
  updated_by?: string | null; // the team's
  updated_at: string | null;
}

/** POST /corrections: one answer about one reading; a later answer to it replaces the first. label_request is
 * "pending" when a correction asks for the frame of its reading to be labelled. The other answers carry no id. */
export interface ApiCorrectionResponse {
  status: string;
  correction_id?: string;
  correction_date?: string;
  reviewed_at?: string;
  label_request?: "pending" | null;
}

// --- Model page (GET/PUT /model/*) -------------------------------------------------------------------

export type AuditStatus = "pending" | "done" | "skipped";

/** One box the model drew on a sampled frame; sku_id is the model label (null = UNRECOGNIZED). On a review frame a box
 * may need a flavour (the auto-labeller could not name it: sku_id null, no Right) and names its can (track_id). */
export interface ApiAuditBox {
  box_id: number;
  sku_id: string | null;
  conf: number;
  box: [number, number, number, number]; // x, y, w, h in frame pixels
  needs_flavour?: boolean;
  track_id?: string;
  /** On a box with no name: the products it may be, offered first. A box named as a product that has look-alikes
   * (same brand) comes this way too, so people pick what they see (spec 2026-11-28-blind-flavour-labels-design). */
  look_alikes?: string[];
}

// scoring frames count in the accuracy numbers; training frames only teach the flavour gallery; review frames carry
// the cans the auto-labeller could not decide, and are never scored either; comparison frames are frames a candidate
// version read differently from the live one, and are never scored
export type AuditPurpose = "scoring" | "training" | "review" | "compare";

/** How a candidate's parallel run stands against the criteria written down before it started. */
export interface ApiVerdict {
  state: "waiting" | "better" | "worse" | "no_difference";
  missing: string[]; // what is still needed before a decision, in words
  p: number;
  sku_drops: string[]; // model labels of the products the candidate is more than 5 points behind on
}

export interface ApiVersionTally {
  frames: number; // judged scoring frames that show both versions
  days: number;
  cand_wins: number; // boxes only the candidate had right
  live_wins: number;
  per_sku: Record<string, { units: number; live_right: number; cand_right: number }>;
}

export interface ApiModelVersion {
  version_id: string;
  status: string; // candidate | parallel | live | replaced | discarded | stopped
  kind?: string;
  parent?: string;
  created_at?: string;
  parallel_started_at?: string;
  stopped_reason?: string;
  decided_by?: string;
  decided_at?: string;
  /** Written by a training run that used people's labels: how many labelled frames, from how many people. */
  label_frames?: number;
  labellers?: number;
}

/** Frames, judged boxes and missed marks of one labeller. */
export interface ApiLabelTally {
  frames: number;
  boxes: number;
  missed: number;
}

/** GET /model/my-labels: what the signed-in labeller labelled. teaching = training, review and comparison frames;
 * in_live_version names the live version only when it was trained with people's labels. */
export interface ApiMyLabels {
  teaching: ApiLabelTally;
  scoring: ApiLabelTally;
  in_live_version: { version_id: string; live_since: string | null; label_frames: number } | null;
}

/** One labeller's agreement with the answer keys in one ISO week (GET /model/labellers, team admins only). */
export interface ApiLabellerRow {
  labeller: string;
  week: string;
  frames: number;
  units: number;
  agree: number;
  agreement: number | null;
}

export interface ApiAnswerKey {
  audit_id: string;
  capture_timestamp?: string;
  answer_key_by?: string;
  answer_key_at?: string;
  sheets_done: number;
  sheets_pending: number;
}

export interface ApiLabellers {
  rows: ApiLabellerRow[];
  keys: ApiAnswerKey[];
  check_every: number;
  /** Labellers no answer key is left for: their checks have stopped. */
  without_key?: string[];
}

export type VersionAction = "put_live" | "discard" | "rollback";

export interface ApiVersionRequest {
  id: string;
  action: VersionAction;
  version_id?: string;
  by: string;
  at: string;
}

export interface ApiVersionsState {
  live?: string;
  previous?: string;
  candidate?: string;
  request?: ApiVersionRequest | null;
  last_result?: { request_id: string; ok: boolean; message: string; at: string } | null;
  runner_seen_at?: string;
}

export interface ApiCameraVersions {
  camera_id: string;
  state: ApiVersionsState;
  versions: ApiModelVersion[]; // newest first
  candidate: { version: string; status: string; tally: ApiVersionTally; verdict: ApiVerdict } | null;
}

export interface ApiModelVersions {
  cameras: ApiCameraVersions[];
}

export interface ApiAuditListItem {
  audit_id: string;
  camera_id: string;
  capture_id: string;
  capture_timestamp: string;
  model_version: string;
  purpose: AuditPurpose;
  status: AuditStatus;
  n_boxes: number;
  labeled_by?: string | null;
  label_rule?: string | null; // the rule it was labelled under ("B" now, "A" before 25/11); null before rules, or not labelled yet
  /** When the frame entered the labelling queue: the order frames are labelled in. */
  queue_at?: string | null;
}

export interface ApiAuditListResponse {
  items: ApiAuditListItem[];
  counts: Record<AuditStatus, number>;
}

export interface ApiAuditVerdict {
  box_id: number;
  verdict: "correct" | "wrong_sku" | "not_product" | "out_of_scope";
  true_sku_id?: string;
}

export interface ApiAuditDetail {
  audit_id: string;
  store_id: string;
  camera_id: string;
  capture_id: string;
  capture_timestamp: string;
  model_version: string;
  purpose: AuditPurpose;
  status: AuditStatus;
  ai_boxes: ApiAuditBox[];
  verdicts: ApiAuditVerdict[];
  missed: { sku_id: string | null; look_alikes?: string[]; x: number; y: number }[];
  missed_groups?: { look_alikes: string[]; name: string }[]; // older backends leave it out
  frame_url: string | null; // signed for 15 minutes; never logged
  sku_choices: { label: string; name: string }[];
  labeled_by?: string;
  labeled_at?: string;
  skip_reason?: string;
  skip_note?: string;
  label_rule?: string;
  misses_checked?: boolean;
}

// --- Label studio (GET/PUT /label/frames/{id}, GET /label/home); mirrors backend/api/handler.py _studio_* ---

/** A product a box can be answered as: its label, the SKU Master name and the photo (null when there is none). */
export interface ApiStudioProduct {
  label: string;
  name: string;
  image_url: string | null;
}

/** One box of the frame: asked (with why; `earlier` only on a box asked again as a check) or kept from an earlier answer. */
export type ApiStudioBox =
  | {
      box_id: number;
      state: "ask";
      reason: "ask" | "unsure" | "new" | "diff" | "check";
      earlier?: { answer: string; from_time: string | null };
    }
  | { box_id: number; state: "kept"; answer: string; from_time: string | null; by: "machine" | "you" | string };

/** A can answered on an earlier frame that has no box here now: asked once ("No box here now"). */
export interface ApiStudioLost {
  lost_id: string;
  box: [number, number, number, number]; // x, y, w, h of its box on the earlier frame
  answer: string; // what it was answered as there
  from_time: string | null;
}

/** A missed-can mark on the frame; kept ones come from an earlier frame of the day. */
export interface ApiStudioMark {
  sku_id: string | null;
  look_alikes?: string[];
  x: number;
  y: number;
  kept: boolean;
  from_time: string | null;
}

/** One frame of the camera's day, for the day strip. */
export interface ApiStudioDayFrame {
  audit_id: string;
  time: string; // HH:MM
  purpose: AuditPurpose;
  status: AuditStatus | "kept" | string;
}

export interface ApiStudioFrame extends ApiAuditDetail {
  products: ApiStudioProduct[];
  studio: {
    keeping: boolean;
    boxes: ApiStudioBox[];
    lost: ApiStudioLost[];
    marks: ApiStudioMark[];
    check: number | null; // box id of the box asked again; its earlier answer is on that box's entry in `boxes`
    day: ApiStudioDayFrame[];
    prefill: { box_id: number; answer: string }[];
    /** A finished frame's (done or skipped) version of its stored answers, to send back with its save; none while it waits. */
    version?: string;
  };
}

/** What the browser sends when it saves a frame: only what the person did. */
export interface ApiStudioSave {
  answers: { box_id: number; answer: string }[];
  lost: { lost_id: string; result: "still" | "gone" | "other"; answer?: string }[];
  missed: { sku_id: string | null; look_alikes?: string[]; x: number; y: number }[];
  check: { box_id: number; first: string } | null;
  /** The version a finished frame was served with: the save is refused (409 FRAME_CHANGED) when its answers changed. */
  version?: string;
}

export interface ApiStudioSaved {
  saved: ApiStudioFrame;
  closed: unknown[]; // frames closed by the save (none while keeping is off)
  next: string | null; // the audit id to open next, or null
}

/** A skip's answer: the frame; with keeping on, for an hourly frame, also the frames the skip let close and the next
 * frame that really waits (as a save's). */
export type ApiSkipped = ApiAuditDetail & { closed?: unknown[]; next?: string | null };

export interface ApiLabelJob {
  kind: "run" | "compare" | "test_day" | "shelf";
  day: string | null;
  audit_ids: string[];
  frames: number;
  boxes: number;
  kept: number;
  closed: number;
  asks: number;
  about: boolean; // asks is an estimate
  minutes: number;
  due: string | null;
  far: number | null;
}

export interface ApiLabelDid {
  days: number;
  answers: number;
  boxes: number;
  frames: number;
  checks: { same: number; asked: number };
  clean_new: number | null;
  min_clean_labels: number | null;
}

export interface ApiLabelHome {
  camera_id: string | null;
  cameras: string[];
  keeping: boolean;
  jobs: ApiLabelJob[];
  did: ApiLabelDid;
}

/** A 95% interval from resampling whole labelled frames; null under 2 frames. */
export type ApiInterval = [number, number] | null;

/** One ratio or mean over labelled frames: value null when nothing was counted (never 0); n = sum of denominators. */
export interface ApiStat {
  value: number | null;
  ci: ApiInterval;
  n: number;
}

export interface ApiKpiValue {
  value: number | null;
  target: [string, number];
  met: boolean | null;
  n: number;
  exact_or_minor?: number | null;
  ci?: ApiInterval; // every KPI but processing time
}

export interface ApiPerSkuRow {
  sku_id: string;
  model_units: number;
  true_units: number;
  id_accuracy: number | null; // named right: boxes named this SKU and right / boxes named this SKU
  missed_units: number;
  confused_as: string | null;
  confused_count: number;
  // older backends leave the rest out
  id_accuracy_ci?: ApiInterval;
  found_right?: number | null; // boxes named this SKU and right / true cans of it
  found_right_ci?: ApiInterval;
  bias_per_frame?: number | null; // mean of model - truth over the frames where either side counted it
  bias_per_frame_ci?: ApiInterval;
  frames?: number; // frames with a true can
  days?: number; // days of those frames (UTC+7)
  enough?: boolean; // 10 frames, 20 true cans, 2 days
  badge?: ReliabilityBadge;
}

export type DayPeriod = "morning" | "afternoon" | "evening";

export interface ApiPeriodSku {
  named_right: number | null;
  found_right: number | null;
  model_units: number;
  true_units: number;
  frames: number;
  days: number;
  enough: boolean;
}

export interface ApiPeriod {
  frames: number;
  overall_identification_accuracy: ApiStat;
  presence_agree: ApiStat;
  per_sku: Record<string, ApiPeriodSku>;
}

/** The Dashboard's 5-minute checks against the truth of the labelled frame inside each; n = SKU rows. */
export interface ApiCheckLevel {
  frames: number;
  count_mae: ApiStat;
  count_bias: ApiStat; // check minus truth: positive counts too many
  presence_agree: ApiStat;
}

/** The worker's display check against the labellers on scoring frames. */
export interface ApiDisplayCheck {
  agree: ApiStat;
  false_not_visible: number;
  false_visible: number;
}

export interface ApiModelSummary {
  n_audits: number;
  /** Answers on these frames (verdicts and marks) and how many were kept from an earlier answer the same day; older backends leave it out. */
  kept?: { answers: number; kept: number };
  old_rule_frames: number; // done frames not labelled under the current rule (B)
  out_of_scope_share: { value: number | null; n: number }; // out_of_scope boxes / all AI boxes; n = boxes
  kpis: Record<string, ApiKpiValue>;
  per_sku: ApiPerSkuRow[];
  missed_flavour_not_visible?: { look_alikes: string[]; units: number; name: string }[]; // older backends leave it out
  confusion: { rows: string[]; cols: string[]; cells: Record<string, number> };
  by_day: {
    day: string;
    audits: number;
    overall_identification_accuracy: number | null;
    unit_count_mae: number | null;
    exact_or_minor_rate: number | null;
  }[];
  // older backends leave these four out; n of presence = SKU rows (one SKU in one frame)
  presence?: { agree: ApiStat; false_empty: ApiStat; missed_empty: ApiStat };
  by_period?: Record<DayPeriod, ApiPeriod>;
  check_level?: ApiCheckLevel;
  display_check?: ApiDisplayCheck;
  model_versions: string[];
  range: { days: number; model_version: string };
  /** Model label -> product name, also for labels the product list no longer shows; older backends leave it out. */
  sku_names?: Record<string, string>;
}

/** Health of one camera-hour; shares are absent when there was nothing to divide by. */
export interface ApiModelHealthItem {
  camera_id: string;
  hour: string; // YYYYMMDD-HH, UTC+7
  captures: number;
  model_versions?: string[];
  conf_median?: number;
  conf_mean?: number;
  flagged_row_pct?: number;
  unrecognized_box_pct?: number;
  units_median?: number;
  units_min?: number;
  units_max?: number;
  jitter?: number;
  duplicate_pairs?: number;
  processing_ms_median?: number;
  processing_ms_p90?: number;
  latency_ms_median?: number;
}

export interface ApiSettingsResponse {
  account: {
    email: string;
    groups: string[];
    readonly: boolean;
  };
  preferences: {
    date_format: string;
    default_landing: string;
  };
  timezone: {
    value: string;
    readonly: boolean;
  };
  flag_threshold: {
    value: number;
    readonly: boolean;
  };
  stores: ApiStore[];
}
