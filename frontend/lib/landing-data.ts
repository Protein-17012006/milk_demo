// Content definitions for the Aura-inspired Project A Landing Page.

export interface HeroPillWord {
  label: string;
  icon: "box" | "camera" | "chart" | "shield";
}

export const HERO_PILL_WORDS: HeroPillWord[] = [
  { label: "shelf stock", icon: "box" },
  { label: "live cameras", icon: "camera" },
  { label: "OSA metrics", icon: "chart" },
  { label: "store privacy", icon: "shield" },
];

export interface HeroMarqueeLogo {
  name: string;
  src: string;
  /** Visual treatment so PNG/JPG/WebP logos blend cleanly as monochrome marks on #161616. */
  treatment: "transparent-dark" | "light-bg" | "dark-bg";
  heightClass: string;
}

export const HERO_MARQUEE_LOGOS: HeroMarqueeLogo[] = [
  {
    name: "AWS",
    src: "/logos/aws.png",
    treatment: "transparent-dark",
    heightClass: "h-[28px] sm:h-[32px]",
  },
  {
    name: "React",
    src: "/logos/REACTJS.png",
    treatment: "transparent-dark",
    heightClass: "h-[30px] sm:h-[34px]",
  },
  {
    name: "Ultralytics YOLO",
    src: "/logos/YOLO.png",
    treatment: "light-bg",
    heightClass: "h-[36px] sm:h-[42px]",
  },
  {
    name: "Meta DINOv2",
    src: "/logos/META.png",
    treatment: "dark-bg",
    heightClass: "h-[38px] sm:h-[44px]",
  },
  {
    name: "LanceDB",
    src: "/logos/LanceDB.png",
    treatment: "transparent-dark",
    heightClass: "h-[24px] sm:h-[28px]",
  },
  {
    name: "GitHub",
    src: "/logos/Github.webp",
    treatment: "light-bg",
    heightClass: "h-[34px] sm:h-[40px]",
  },
];

export const PROMISE_ITEMS = [
  {
    title: "Real-time smoothed inventory",
    body: "Lower-median smoothing across recent captures filters single-frame noise so shelf counts stay rock solid.",
  },
  {
    title: "Privacy-first blurred frames",
    body: "Every face is blurred before leaving the counter. Frames stay inside private TLS-only S3 buckets behind 15-minute presigned links.",
  },
  {
    title: "Audited 12 Datagent KPIs",
    body: "Hourly sampled frames, interactive browser labeling, and 95% frame-bootstrap confidence intervals keep every number honest.",
  },
  {
    title: "Zero on-site AWS credentials",
    body: "Decoupled S3 Event → SQS → Lambda ingestion keeps store hardware isolated and scales effortlessly across locations.",
  },
];

export interface FeatureTabSlide {
  id: string;
  tabLabel: string;
  title: string;
  description: string;
  badge: string;
  accentFrom: string;
  accentTo: string;
  mockHeader: string;
  mockAlert1Title: string;
  mockAlert1Time: string;
  mockAlert2Title: string;
  mockAlert2Time: string;
  mockStatLabel: string;
  mockStatValue: string;
}

export const FEATURE_TAB_SLIDES: FeatureTabSlide[] = [
  {
    id: "sku-counting",
    tabLabel: "LIVE SKU COUNTING",
    title: "Live SKU Counting & Grouping",
    description:
      "Track every milk carton and snack can across monitored stores. SKUs are automatically mapped from model aliases to official packaging names, grouped by brand and product line, and refreshed every 15 seconds.",
    badge: "Category",
    accentFrom: "#1E3A5F",
    accentTo: "#0F172A",
    mockHeader: "DEMO-S01 · Live Stock",
    mockAlert1Title: "Vinamilk 100% Unsweetened 180ml · 18 units",
    mockAlert1Time: "Just now",
    mockAlert2Title: "TH true MILK 180ml (Combined) · 14 units",
    mockAlert2Time: "15s ago",
    mockStatLabel: "Confidence (weighted)",
    mockStatValue: "0.94",
  },
  {
    id: "shelf-metrics",
    tabLabel: "5-MIN SHELF METRICS",
    title: "5-Minute Shelf Metrics & Alerts",
    description:
      "An EventBridge state machine evaluates opening-hours 5-minute buckets to compute On-Shelf Availability (OSA), Restock Rate, and verified Out-of-Stock, Low Stock, Depleted, and Restocked events.",
    badge: "Dashboard",
    accentFrom: "#312E81",
    accentTo: "#1E1B4B",
    mockHeader: "Shelf Engine · 5m Tick",
    mockAlert1Title: "OOS confirmed (2 consecutive checks)",
    mockAlert1Time: "2m ago",
    mockAlert2Title: "Before & After photos archived (90d)",
    mockAlert2Time: "2m ago",
    mockStatLabel: "On-Shelf Availability",
    mockStatValue: "92.4%",
  },
  {
    id: "review-queue",
    tabLabel: "HUMAN REVIEW QUEUE",
    title: "Human-in-the-Loop Review Queue",
    description:
      "Detections below the 0.70 confidence threshold or unrecognized products are deduplicated per camera, SKU, and flag reason so field teams can inspect zoomed bounding boxes and confirm or submit corrections.",
    badge: "Validation",
    accentFrom: "#3B1D36",
    accentTo: "#1A1021",
    mockHeader: "Review Queue · Flagged",
    mockAlert1Title: "Low confidence (0.64) — open SVG Frame Viewer",
    mockAlert1Time: "4m ago",
    mockAlert2Title: "Correction saved to DynamoDB corrections",
    mockAlert2Time: "9m ago",
    mockStatLabel: "Flag Threshold",
    mockStatValue: "0.70",
  },
  {
    id: "model-quality",
    tabLabel: "12 DATAGENT KPIS",
    title: "Model Quality & Audit Labeler",
    description:
      "Every hour the backend samples scoring and training frames in opening hours. Teams label boxes directly in the browser to compute all 12 Datagent KPIs, 95% bootstrap intervals, confusion matrices, and reliability badges.",
    badge: "Model",
    accentFrom: "#134E4A",
    accentTo: "#0B2926",
    mockHeader: "Model Quality · 95% CI",
    mockAlert1Title: "SKU Identification Accuracy · 91.2% [87.4–94.6%]",
    mockAlert1Time: "14d window",
    mockAlert2Title: "Hourly health: 0 duplicate pairs (IoU ≥ 0.5)",
    mockAlert2Time: "1h ago",
    mockStatLabel: "Bootstrap Draws",
    mockStatValue: "400×",
  },
  {
    id: "face-privacy",
    tabLabel: "FACE PRIVACY & S3",
    title: "Face Privacy & 3-Layer Security",
    description:
      "Shoppers' faces are blurred on the GPU counter before frames reach S3. Access is guarded by AWS WAFv2, Cognito SRP + TOTP MFA, 3-tier RBAC, and short-lived 15-minute presigned GET URLs.",
    badge: "Security",
    accentFrom: "#1E293B",
    accentTo: "#0F172A",
    mockHeader: "Security · ap-southeast-1",
    mockAlert1Title: "WAFv2 + Cognito JWT Authorizer active",
    mockAlert1Time: "Protected",
    mockAlert2Title: "S3 Block Public Access + TLS-only enforced",
    mockAlert2Time: "Verified",
    mockStatLabel: "Presigned URL TTL",
    mockStatValue: "15 min",
  },
  {
    id: "csv-export",
    tabLabel: "CSV & WAREHOUSE EXPORT",
    title: "Datagent CSV & Athena Warehouse",
    description:
      "Download byte-accurate 16-column CV Output and 10-column Capture Log CSVs with UTF-8 BOM for Vietnamese Excel. Hourly official captures archive automatically to partitioned S3 JSONL for Glue and Athena.",
    badge: "Exports",
    accentFrom: "#431407",
    accentTo: "#1C1917",
    mockHeader: "Warehouse · Glue / Athena",
    mockAlert1Title: "cv-output.csv · 16 columns + UTF-8 BOM",
    mockAlert1Time: "Ready",
    mockAlert2Title: "Hourly official snapshot archived to S3",
    mockAlert2Time: "1h ago",
    mockStatLabel: "Schema Parity",
    mockStatValue: "100%",
  },
];

export interface MonitorCardItem {
  id: string;
  overlayTitle: string;
  title: string;
  description: string;
  gradient: string;
  metricBig: string;
  metricSub: string;
  pillText: string;
}

export const MONITOR_CARDS: MonitorCardItem[] = [
  {
    id: "oos-detection",
    overlayTitle: "Out-of-stock\ngaps on shelf",
    title: "Out-of-Stock Detection",
    description:
      "Confirms true stockouts only after two consecutive 5-minute checks at zero units, filtering shoppers walking past the display.",
    gradient: "linear-gradient(160deg, #3A4634 0%, #1F261C 100%)",
    metricBig: "0 units",
    metricSub: "Confirmed across 2×5m checks",
    pillText: "OOS · 10 min hold",
  },
  {
    id: "low-stock",
    overlayTitle: "Low stock &\nrapid depletion",
    title: "Depletion & Restock Tracking",
    description:
      "Detects drops of 3+ units, low-stock warnings (1–2 left), and restock surges while measuring exact out-of-stock duration in minutes.",
    gradient: "linear-gradient(160deg, #27374A 0%, #16202C 100%)",
    metricBig: "+14 units",
    metricSub: "Restocked · ended 35 min OOS",
    pillText: "RESTOCKED",
  },
  {
    id: "display-check",
    overlayTitle: "Blocked camera\n& display away",
    title: "Display Visibility Check",
    description:
      "Automatically detects when a cabinet is moved or obstructed so unmeasured hours never trigger false stockouts or zero out live stock.",
    gradient: "linear-gradient(160deg, #5A3A24 0%, #2C1B10 100%)",
    metricBig: "9.5h / 10h",
    metricSub: "Measured opening-hour coverage",
    pillText: "Display Visible",
  },
  {
    id: "frame-viewer",
    overlayTitle: "Tiny boxes on\n4K store frames",
    title: "Auto-Zoom SVG Frame Viewer",
    description:
      "Draws crisp bounding boxes directly over blurred S3 frames in SVG and automatically zooms into the product cluster without re-encoding.",
    gradient: "linear-gradient(160deg, #2E294E 0%, #17142B 100%)",
    metricBig: "2560×1440",
    metricSub: "Zero server-side re-encoding",
    pillText: "SVG Focus Zoom",
  },
  {
    id: "reliability",
    overlayTitle: "Per-SKU model\nreliability",
    title: "Reliability Badges & Drift",
    description:
      "Surfaces High, Medium, and Low trust badges on every product row and shelf alert using 14-day audited scoring frames.",
    gradient: "linear-gradient(160deg, #1E3A4C 0%, #10202B 100%)",
    metricBig: "High ≥90%",
    metricSub: "Lower 95% CI on precision & recall",
    pillText: "14-Day Audited",
  },
];

export interface EditorialQuote {
  source: string;
  quote: string;
}

export const EDITORIAL_QUOTES: EditorialQuote[] = [
  {
    source: "Datagent Spec",
    quote:
      "“Every capture flows through one idempotent serverless writer—delivering byte-accurate 16-column CV Output CSVs and audited KPIs without touching store hardware.”",
  },
  {
    source: "AWS Serverless",
    quote:
      "“With S3 Events, SQS buffers, DynamoDB pre-aggregated rollups, and WAFv2-protected APIs in Singapore, dashboards stay sub-second at a fraction of always-on server cost.”",
  },
  {
    source: "Shelf Reliability",
    quote:
      "“Combining lower-median smoothing, display visibility checks, and two-step 5-minute confirmation turns noisy CCTV streams into alerts store teams actually trust.”",
  },
  {
    source: "Privacy by Design",
    quote:
      "“Faces are blurred before any image leaves the GPU counter, buckets stay locked private over TLS, and every frame link expires automatically in 15 minutes.”",
  },
];

export const TRUST_MARQUEE_ITEMS = [
  { stars: true, text: "16-column Datagent CSV parity" },
  { stars: false, text: "AWS WAFv2 + Cognito TOTP MFA" },
  { stars: true, text: "95% Frame-Bootstrap CI on 12 KPIs" },
  { stars: false, text: "100% Face-Blurred Private S3 Frames" },
  { stars: true, text: "5-Minute Automated Shelf State Machine" },
  { stars: false, text: "11 DynamoDB Tables with PITR + SSE" },
  { stars: true, text: "Next.js 16 Static Export on AWS Amplify" },
];

export interface DataFlowStage {
  id: string;
  step: string;
  title: string;
  description: string;
  nodeTitle: string;
  nodeSub: string;
  payloadTag: string;
  payloadPreview: string;
  icon: "camera" | "cpu" | "database" | "dashboard";
}

export const DATA_FLOW_STAGES: DataFlowStage[] = [
  {
    id: "camera",
    step: "Stage 1",
    title: "Store CCTV captures live shelf video",
    description:
      "A 4K store camera streams over encrypted RTSPS/SRT through the store relay to the MediaMTX hub in AWS Singapore—no video is ever recorded.",
    nodeTitle: "Store CCTV → MediaMTX Hub",
    nodeSub: "CAM-S01-A · RTSPS / SRT encrypted stream",
    payloadTag: "FRAME IN",
    payloadPreview: "2560×1440 newest frame · ROI cropped · zero local storage",
    icon: "camera",
  },
  {
    id: "ai",
    step: "Stage 2",
    title: "AI detects SKUs & blurs all faces",
    description:
      "The GPU counter runs YOLO26s + DINOv2-S + LanceDB to locate and classify each unit, checks display visibility, and blurs shoppers' faces before upload.",
    nodeTitle: "GPU AI Worker (YOLO26s + DINOv2)",
    nodeSub: "Detect boxes · Classify SKUs · Blur faces",
    payloadTag: "AI OUTPUT",
    payloadPreview: "18 units · conf 0.94 · faces_blurred: 2 · display_visible: true",
    icon: "cpu",
  },
  {
    id: "cloud",
    step: "Stage 3",
    title: "Serverless backend validates & smooths",
    description:
      "Hub writes JSON + blurred frames to S3 → SQS → IngestLambda validates 16/10 columns, deduplicates, maps aliases, applies lower-median smoothing, and runs 5-min OSA/OOS rollups.",
    nodeTitle: "S3 → SQS → IngestLambda + DynamoDB",
    nodeSub: "Dedupe · Alias map · lower_median(3) · 5-min shelf tick",
    payloadTag: "PROCESSED",
    payloadPreview: "latest_stock updated · check#20261203-1000 · hour#/day# rollup",
    icon: "database",
  },
  {
    id: "dashboard",
    step: "Stage 4",
    title: "Live Dashboard & Datagent CSV display",
    description:
      "Next.js fetches JWT-authorized REST APIs behind AWS WAFv2 + Cognito MFA, displays live counts, zoomed SVG bounding boxes, Before/After event photos, and 16-column CSV exports.",
    nodeTitle: "WAFv2 + API Gateway → Next.js Dashboard",
    nodeSub: "Cognito MFA · 3-tier RBAC · 15m presigned frame URLs",
    payloadTag: "LIVE UI",
    payloadPreview: "OSA 92.4% · 48 on-shelf units · cv-output.csv (16 cols BOM)",
    icon: "dashboard",
  },
];

export const FOOTER_LINKS = [
  { label: "Home Workspace", href: "/home" },
  { label: "Reports Dashboard", href: "/dashboard" },
  { label: "Category & SKUs", href: "/category" },
  { label: "Model Quality", href: "/model" },
  { label: "Workspace Settings", href: "/settings" },
  { label: "Sign in", href: "/login" },
];
