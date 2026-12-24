"use client";

// Everything the camera knows about one product, in a window over Category.

import React, { useCallback, useEffect, useRef, useState } from "react";
import { Maximize2 } from "lucide-react";
import { ApiError, createApiClient } from "@/lib/api";
import type { ApiProduct, ApiProductDetail, ApiReviewQueueItem } from "@/lib/api-types";
import { useAuth } from "@/lib/auth";
import { aboutText, heldDetail, photoNote } from "@/lib/category-list";
import { count } from "@/lib/format";
import { cardReading, checkedText, type Answer, type Reading } from "@/lib/reading-answer";
import { reliabilitySentence } from "@/lib/reliability-ui";
import { readingsToCheck } from "@/lib/team-work";
import { timeText } from "@/lib/time";
import { unitPicture } from "@/lib/unit-picture";
import { BoxedPhoto, oneLayer } from "@/components/common/BoxedPhoto";
import { FrameView } from "@/components/common/FrameView";
import { Unit } from "@/components/common/ShelfParts";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { LoadFailed, Notice } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { StockState } from "@/components/ui/StockState";
import { ReadingQuestion } from "./WrongForm";

const PHOTO = "h-[min(40dvh,300px)] w-full rounded-xl bg-[var(--surface-subtle)]";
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
  else if (!cv) photo = failed ? <LoadFailed what="The photo" onRetry={() => void load()} /> : <Skeleton className={PHOTO} />;
  else if (!url) photo = <p className="text-body text-[var(--text-muted)]">Photo no longer kept</p>;
  else
    photo = (
      <div className="relative">
        <BoxedPhoto
          url={url}
          label={`${product.sku_name}, ${count(inPhoto, "unit")} outlined`}
          layers={layers}
          focus={cv.bounding_box}
          close
          numbered
          className={PHOTO}
          loading={<Skeleton className={PHOTO} />}
          failed={<LoadFailed what="The photo" onRetry={() => void load()} />}
        />
        <div className="mt-2 flex justify-end">
          <Button icon={Maximize2} onClick={() => void openLarge()}>
            Open large
          </Button>
        </div>
      </div>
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
        size={680}
        title={product.sku_name}
        note={aboutText(product) || undefined}
        picture={
          <span className="flex h-12 w-10 shrink-0 items-end justify-center border-b-[1.5px] border-[var(--steel)] [--mm:0.196px]">
            <Unit picture={unitPicture(product)} />
          </span>
        }
        onClose={onClose}
      >
        <div className="space-y-3">
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
            {listed && (
              <span className="text-body text-[var(--text-muted)]">
                <span data-units={away ? "" : product.unit_count} className="text-number font-semibold text-[var(--text-primary)]">
                  {away ? "–" : product.unit_count}
                </span>
                {!away && ` ${product.unit_count === 1 ? "unit" : "units"}`}
              </span>
            )}
            {product.stock_status ? (
              <StockState status={product.stock_status} old={old} />
            ) : (
              <span className="text-note text-[var(--text-muted)]">Not on the shelf plan</span>
            )}
            {readAt && (
              <span className="ml-auto text-note text-[var(--text-muted)]">last reading {timeText(readAt, now)}</span>
            )}
          </p>
          {photo}
          {seen && note && <p className="text-body text-[var(--text-secondary)]">{note}</p>}
          {product.reliability && <p className="text-body text-[var(--text-secondary)]">{reliabilitySentence(product.reliability)}</p>}
          {team && cv && seen && (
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
                    onSend={(answer) => send(reading, answer)}
                    onEditing={setEditing}
                  />
                )
              )}
            </div>
          )}
          {team && (
            <details className="text-note text-[var(--text-muted)]">
              <summary className="cursor-pointer py-3">For tracing</summary>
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
