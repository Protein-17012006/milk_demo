"use client";

// The card of one product over the page somebody is on. Home and the Dashboard put <ProductWindow /> at their end and
// call openProduct: the card opens in place under the page's own address, Esc and the browser's Back close it, and the
// focus goes back to the row it came from. Category, which also lists products off the plan, opens the same card itself.

import React, { Suspense, useEffect, useRef } from "react";
import { useSearchParams } from "next/navigation";
import { createApiClient } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { closeWindow, findProduct, openWindow, splitList } from "@/lib/category-list";
import { answerPayload, type Answer, type Reading } from "@/lib/reading-answer";
import { readingOf } from "@/lib/reading-line";
import { useNow } from "@/lib/use-now";
import { useShelf } from "@/lib/use-shelf";
import { ProductCard } from "./ProductCard";

const here = () => window.location.pathname + window.location.search;

/** Opens the card of a product over this page. */
export const openProduct = (name: string): void =>
  openWindow(window.history, here(), `${window.location.pathname}?product=${encodeURIComponent(name)}`);

export function ProductWindow() {
  // the address is read in the browser: only this part of the page waits for it
  return (
    <Suspense>
      <Opened />
    </Suspense>
  );
}

function Opened() {
  const asked = useSearchParams().get("product");
  const { hasGroup, getIdToken } = useAuth();
  const { data } = useShelf();
  const now = useNow();
  const closing = useRef(false); // going back takes a moment; a second close must not go back twice
  useEffect(() => {
    closing.current = false;
  }, [asked]);

  const items = data?.items ?? [];
  const product = asked ? findProduct(items, asked) : null;
  if (!data || !product) return null;
  const reading = readingOf(data.displays, now, { asOf: data.as_of });

  const send = (of: Reading, answer: Answer) => {
    const body = answerPayload(of, answer);
    return body ? createApiClient(getIdToken).submitCorrection(body) : Promise.reject(new Error("Nothing to save."));
  };
  const close = () => {
    if (closing.current) return;
    closing.current = true;
    closeWindow(window.history, here());
  };

  return (
    <ProductCard
      key={product.sku_id}
      product={product}
      products={items}
      listed={!splitList(items).rest.includes(product)}
      old={reading.old}
      readAt={reading.at}
      now={now}
      team={hasGroup("field_team", "team_admin")}
      queue={null}
      onSend={send}
      onReread={() => Promise.resolve(null)}
      onClose={close}
    />
  );
}
