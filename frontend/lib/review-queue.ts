/**
 * The review queue: readings the model was unsure about, and whether a person has answered each.
 * Statuses are the Validation Card's (docs/NHAT-P01.md 6.2): "Chờ duyệt" until someone confirms the AI
 * ("Đã xác nhận") or saves a correction ("Đã sửa"). A new flagged reading sets its item back to "Chờ duyệt".
 */
const CHECKED = new Set(["Đã xác nhận", "Đã sửa", "Không chắc", "Không phải hàng mình"]);

/** True until a person has answered (right, wrong, unsure, not one of ours); an unknown status is still waiting. */
export const isWaiting = (status: string | null | undefined) => !CHECKED.has(status ?? "");

export interface ReviewSummary {
  waiting: number;
  waitingLowConfidence: number;
  waitingUnrecognized: number;
  checked: number;
}

export function reviewSummary(items: { status?: string | null; flag_reason?: string | null }[]): ReviewSummary {
  const summary: ReviewSummary = { waiting: 0, waitingLowConfidence: 0, waitingUnrecognized: 0, checked: 0 };
  for (const item of items) {
    if (!isWaiting(item.status)) {
      summary.checked += 1;
      continue;
    }
    summary.waiting += 1;
    if (item.flag_reason === "Low Confidence") summary.waitingLowConfidence += 1;
    if (item.flag_reason === "Unrecognized") summary.waitingUnrecognized += 1;
  }
  return summary;
}
