"use client";

// Everything the camera knows about one product, in a window over the page: its number and state, the shelf photo it comes
// from, how far the count can be trusted, what changed, and for the team the answer about the reading.

import React, { useCallback, useEffect, useRef, useState } from "react";
import { ChevronRight } from "lucide-react";
import { ApiError, createApiClient } from "@/lib/api";
import type { ApiProduct, ApiProductDetail, ApiReviewQueueItem } from "@/lib/api-types";
import { useAuth } from "@/lib/auth";
import { checkText } from "@/lib/check-shelf";
import { aboutText, heldDetail, photoNote } from "@/lib/category-list";
import { count } from "@/lib/format";
import { cardReading, checkedText, type Answer, type Reading } from "@/lib/reading-answer";
import { reliabilitySentence } from "@/lib/reliability-ui";
import { readingsToCheck } from "@/lib/team-work";
import { countsTwoKinds, TWO_KINDS } from "@/lib/shelf-list";
import { timeText } from "@/lib/time";
import { useShelfRows } from "@/lib/use-shelf";
import { BoxedPhoto, oneLayer } from "@/components/common/BoxedPhoto";
import { FrameView } from "@/components/common/FrameView";
import { PhotoPaper } from "@/components/common/PhotoPaper";
import { ProductPicture } from "@/components/common/ProductRow";
import { FOCUS } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { LoadFailed, Notice } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { StockState } from "@/components/ui/StockState";
import { CardChanges } from "./CardChanges";
import { ReadingQuestion } from "./WrongForm";

const SHAPE = "h-[min(44dvh,380px)] max-sm:h-[min(34dvh,300px)]";
const SAVED = "Saved.";
/** A photo link lives 15 minutes. */
const LINK_OLD_MS = 10 * 60_000;

interface ProductCardProps {
  product: ApiProduct;
  products: ApiProduct[];
  /** In the store's list, so its number may be told; the rest of the catalogue has none. */
  listed: boolean;
  old: boolean;
  /** When the shelf was last read, whether or not this product was on it. */
  readAt: string | null;
  now: Date;
  team: boolean;
  queue: ApiReviewQueueItem[] | null;
  onSend: (reading: Reading, answer: Answer) => Promise<unknown>;
  onReread: () => Promise<unknown>;
  onClose: () => void;
}

export function ProductCard({ product, products, listed, old, readAt, now, team, queue, onSend, onReread, onClose }: ProductCardProps) {
  const { getIdToken } = useAuth();
  const { seenOf } = useShelfRows();
  const again = seenOf(product); // counted 0, and the camera saw it since
  const [detail, setDetail] = useState<{ data: ApiProductDetail; at: number } | null>(null);
  const [failed, setFailed] = useState(false);
  const [large, setLarge] = useState(false);
  // said about one reading, and gone with it
  const [notice, setNotice] = useState<{ readingId?: string | null; text: string } | null>(null);
  const editing = useRef(false); // a newer reading must not take the place of the one being corrected
  const skipped = useRef(false); // one came meanwhile and is read when the form closes
  const held = useRef<{ data: ApiProductDetail; at: number } | null>(null);

  const load = useCallback(
    () =>
      createApiClient(getIdToken)
        .getProductDetail(product.sku_id)
        .then(
          (data) => {
            const kept = heldDetail(held.current?.data ?? null, data, editing.current);
            if (kept === data) held.current = { data, at: Date.now() };
            setDetail(held.current);
            setFailed(false);
            return kept;
          },
          () => {
            setFailed(true);
            return null;
          }
        ),
    [getIdToken, product.sku_id]
  );

  // the number on the card moves with the list; the photo follows it
  useEffect(() => {
    if (editing.current) skipped.current = true;
    else void load();
  }, [load, product.capture_timestamp]);

  const setEditing = useCallback(
    (value: boolean) => {
      editing.current = value;
      if (value || !skipped.current) return;
      skipped.current = false;
      void load();
    },
    [load]
  );

  const cv = detail?.data.cv_output;
  const url = cv?.frame_presigned_url;
  const away = product.stock_status === "NOT_IN_VIEW";
  const seen = Boolean(product.capture_timestamp) && (!cv || Boolean(cv.capture_timestamp));
  const layers = oneLayer(product.sku_name, cv?.bounding_box ?? []);
  const inPhoto = cv?.bounding_box.length ?? 0;
  const note =
    cv &&
    !again &&
    photoNote(
      {
        units: product.unit_count,
        status: product.stock_status ?? null,
        notInView: product.not_in_view ?? null,
        numbered: listed && !away,
        shown: inPhoto,
        takenAt: cv.capture_timestamp,
      },
      now
    );

  const waiting = cv && readingsToCheck(queue ?? []).find((q) => q.reading_id === cv.reading_id);
  const reading = waiting ?? (cv ? cardReading(cv, product.sku_id) : null);
  const planned = product.in_shelf_plan === true; // only what the plan lists has changes
  const checked = checkedText(detail?.data.validation, product.sku_id, now);

  const send = async (of: Reading, answer: Answer): Promise<boolean> => {
    let refused: string | null = null;
    try {
      await onSend(of, answer);
      setNotice({ readingId: of.reading_id, text: SAVED });
    } catch (error) {
      if (!(error instanceof ApiError) || error.code !== "READING_REPLACED") return false;
      refused = error.message;
    }
    editing.current = false;
    skipped.current = false;
    const [fresh] = await Promise.all([load(), onReread()]);
    // what is said belongs to the reading now on the card: a newer one may have come while the form was open
    const shown = fresh ? fresh.cv_output.reading_id : of.reading_id;
    if (refused) setNotice({ readingId: shown, text: refused });
    else if (shown !== of.reading_id) setNotice({ readingId: shown, text: "Saved. The shelf was read again since." });
    return true;
  };

  const openLarge = async () => {
    if (detail && Date.now() - detail.at > LINK_OLD_MS) await load();
    setLarge(true);
  };

  let photo: React.ReactNode;
  if (!seen) photo = <p className="text-body text-[var(--text-muted)]">The camera has not seen this product.</p>;
  else if (!cv && failed) photo = <LoadFailed what="The photo" onRetry={() => void load()} />;
  else if (cv && !url) photo = <p className="text-body text-[var(--text-muted)]">Photo no longer kept</p>;
  else
    photo = (
      <PhotoPaper
        name="Card"
        words={cv?.capture_timestamp ? `Photo ${timeText(cv.capture_timestamp, now)}` : "Shelf photo"}
        units={cv ? inPhoto : null}
        shape={SHAPE}
        open={cv ? { label: "Open large", act: () => void openLarge() } : undefined}
      >
        {cv && url ? (
          <BoxedPhoto
            url={url}
            label={`${product.sku_name}, ${count(inPhoto, "unit")} outlined`}
            layers={layers}
            focus={cv.bounding_box}
            fill
            className="h-full w-full"
            loading={<Skeleton className="h-full w-full" />}
            failed={
              <div className="relative z-10 flex h-full items-center bg-[var(--surface-elevated)] p-3 text-[var(--text-primary)]">
                <LoadFailed what="The photo" onRetry={() => void load()} className="w-full" />
              </div>
            }
          />
        ) : (
          <Skeleton className="h-full w-full" />
        )}
      </PhotoPaper>
    );

  const tracing = [
    ["SKU code", product.sku_id],
    ["Barcode", product.barcode],
    ["Confidence", (cv?.confidence_score ?? product.confidence_score)?.toFixed(2)],
    ["Reading id", cv?.reading_id],
    ["Capture id", cv?.capture_id],
  ];

  return (
    <>
      <Dialog
        name="product-card"
        addressed
        size={planned ? 1040 : 680}
        title={product.sku_name}
        note={aboutText(product) || undefined}
        picture={<ProductPicture imageUrl={product.image_url} size={44} />}
        onClose={onClose}
      >
        <div className={`grid gap-x-8 gap-y-5 ${planned ? "lg:grid-cols-[minmax(0,1fr)_360px] lg:grid-rows-[auto_1fr]" : ""}`}>
          <div className="min-w-0 space-y-3">
            <div>
              <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
                {listed && (
                  <span className="text-body text-[var(--text-muted)]">
                    <span data-units={away ? "" : product.unit_count} className="text-number font-semibold text-[var(--text-primary)]">
                      {away ? "–" : product.unit_count}
                    </span>
                    {!away && ` ${product.unit_count === 1 ? "unit" : "units"}`}
                  </span>
                )}
                {product.stock_status ? (
                  <StockState status={product.stock_status} check={again?.lately ?? false} old={old} fit />
                ) : (
                  <span className="text-note text-[var(--text-muted)]">Not on the shelf plan</span>
                )}
                {readAt && <span className="ml-auto text-note text-[var(--text-muted)]">last reading {timeText(readAt, now)}</span>}
              </p>
              {again && (
                <p data-check-text className="text-body">
                  {checkText(again, now)}
                </p>
              )}
              {countsTwoKinds(product.sku_name) && <p className="text-body text-[var(--text-secondary)]">{TWO_KINDS}</p>}
            </div>
            {photo}
            {seen && note && <p className="text-body text-[var(--text-secondary)]">{note}</p>}
            {product.reliability && <p className="text-body text-[var(--text-secondary)]">{reliabilitySentence(product.reliability)}</p>}
          </div>
          {planned && (
            <div className="min-w-0 lg:col-start-2 lg:row-span-2 lg:row-start-1">
              <CardChanges sku={product.sku_id} again={again} team={team} now={now} />
            </div>
          )}
          {team && (
            <div className="min-w-0 space-y-2">
              {cv && seen && (
                <div data-team-answer className="space-y-2 border-t border-[var(--border-subtle)] pt-3">
                  {notice && notice.readingId === cv.reading_id && !(checked && notice.text === SAVED) && <Notice>{notice.text}</Notice>}
                  {checked ? (
                    <p className="text-body">
                      {checked}
                      {detail?.data.validation?.label_request === "queued" && ". Its photo is on the Label page."}
                    </p>
                  ) : (
                    reading && (
                      <ReadingQuestion
                        key={reading.reading_id}
                        reading={reading}
                        products={products}
                        wrongOnly={!waiting}
                        read={waiting && cv.capture_timestamp ? `The photo of ${timeText(cv.capture_timestamp, now)} was read as ${count(reading.unit_count, "unit")}.` : undefined}
                        onSend={(answer) => send(reading, answer)}
                        onEditing={setEditing}
                      />
                    )
                  )}
                </div>
              )}
              <details className="group text-note text-[var(--text-muted)]">
                <summary className={`flex w-fit cursor-pointer list-none items-center gap-2 py-2 [&::-webkit-details-marker]:hidden hover:text-[var(--text-primary)] ${FOCUS}`}>
                  <ChevronRight aria-hidden="true" className="h-4 w-4 shrink-0 transition-transform group-open:rotate-90 motion-reduce:transition-none" />
                  For tracing
                </summary>
                <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
                  {tracing.map(
                    ([label, value]) =>
                      value && (
                        <React.Fragment key={label}>
                          <dt>{label}</dt>
                          <dd className="break-all text-[var(--text-secondary)]">{value}</dd>
                        </React.Fragment>
                      )
                  )}
                </dl>
              </details>
            </div>
          )}
        </div>
      </Dialog>
      {large && url && cv && (
        <FrameView
          url={url}
          title={product.sku_name}
          takenAt={cv.capture_timestamp}
          now={now}
          facesBlurred={cv.faces_blurred ?? 0}
          layers={layers}
          onClose={() => setLarge(false)}
          onRetry={() => void load()}
        />
      )}
    </>
  );
}
