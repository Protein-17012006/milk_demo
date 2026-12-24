"use client";

// The card of one product over the page somebody is on. Home, the Dashboard and Category put <ProductWindow /> at their
// end and call openProduct: the card opens in place under the page's own address, Esc and the browser's Back close it, and
// the focus goes back to the product's row, wherever it stands by then.

import React, { Suspense, useCallback, useEffect, useRef } from "react";
import { useSearchParams } from "next/navigation";
import { createApiClient } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { closeWindow, findProduct, openWindow, splitList } from "@/lib/category-list";
import { answerPayload, type Answer, type Reading } from "@/lib/reading-answer";
import { readingOf } from "@/lib/reading-line";
import { useNow } from "@/lib/use-now";
import { useReviewQueue, type ReviewQueue } from "@/lib/use-review-queue";
import { useShelf } from "@/lib/use-shelf";
import { ProductCard } from "./ProductCard";

const here = () => window.location.pathname + window.location.search;

/** Opens the card of a product over this page. */
export const openProduct = (name: string): void =>
  openWindow(window.history, here(), `${window.location.pathname}?product=${encodeURIComponent(name)}`);

/** Closes the window an address opened. Going back takes a moment, and a second press must not go back twice: each address
 * is closed once. */
export function useCloseWindow(): () => void {
  const params = useSearchParams();
  const closing = useRef(false);
  useEffect(() => {
    closing.current = false;
  }, [params]);
  return useCallback(() => {
    if (closing.current) return;
    closing.current = true;
    closeWindow(window.history, here());
  }, []);
}

/** Sends the team's answer about a reading; rejects when it was not saved. */
export function useSendAnswer() {
  const { getIdToken } = useAuth();
  return useCallback(
    (of: Reading, answer: Answer) => {
      const body = answerPayload(of, answer);
      return body ? createApiClient(getIdToken).submitCorrection(body) : Promise.reject(new Error("Nothing to save."));
    },
    [getIdToken]
  );
}

/** A new reading can move a row to another part of the list, and the row that was pressed is then gone from the page. */
function focusRow(name: string) {
  if (document.querySelector("dialog[open]")) return;
  const row = document.querySelector(`[data-sku-row="${CSS.escape(name)}"]`);
  const target = row?.matches("a, button") ? row : row?.querySelector("a, button");
  if (target instanceof HTMLElement) return target.focus();
  // the list leaves it out (in stock on Home, or a long list): the focus stays inside the page, not at its very top
  const main = document.querySelector("main");
  if (document.activeElement !== document.body || !main) return;
  main.tabIndex = -1;
  main.style.outline = "none";
  main.focus({ preventScroll: true });
}

interface ProductWindowProps {
  /** The page's own queue of readings, where it holds one; else the card reads it. */
  queue?: ReviewQueue;
  /** The team's answer about a reading was saved. */
  onAnswered?: () => void;
}

export function ProductWindow(props: ProductWindowProps) {
  // the address is read in the browser: only this part of the page waits for it
  return (
    <Suspense>
      <Opened {...props} />
    </Suspense>
  );
}

function Opened({ queue, onAnswered }: ProductWindowProps) {
  const asked = useSearchParams().get("product");
  const { hasGroup } = useAuth();
  const team = hasGroup("field_team", "team_admin");
  const { data } = useShelf();
  const now = useNow();
  const close = useCloseWindow();
  const send = useSendAnswer();

  const items = data?.items ?? [];
  const product = asked ? findProduct(items, asked) : null;
  const reading = data ? readingOf(data.displays, now, { asOf: data.as_of }) : null;
  const own = useReviewQueue(team && !queue && product !== null, reading ? (reading.at ?? "") : null);
  const { items: waiting, reread } = queue ?? own;

  const name = product?.sku_name;
  useEffect(() => {
    if (!name) return;
    return () => void setTimeout(() => focusRow(name)); // once the window has given the focus back itself
  }, [name]);

  if (!product || !reading) return null;
  return (
    <ProductCard
      key={product.sku_id}
      product={product}
      products={items}
      listed={!splitList(items).rest.includes(product)}
      old={reading.old}
      readAt={reading.at}
      now={now}
      team={team}
      queue={waiting}
      onSend={(of, answer) => send(of, answer).then(onAnswered)}
      onReread={reread}
      onClose={close}
    />
  );
}
