"use client";

// The button that shows the last photo of the shelf, on Home and the Dashboard, and the photo itself with the outlines of
// what was counted in it.

import React, { useState } from "react";
import { Camera } from "lucide-react";
import type { ApiProductsResponse, ApiShelfFrame } from "@/lib/api";
import { frameLegend } from "@/lib/shelf-now";
import { useShelf } from "@/lib/use-shelf";
import { Button } from "@/components/ui/Button";
import { LoadFailed } from "@/components/ui/Notice";
import { FrameView } from "./FrameView";

// A signed photo link lives 15 minutes: a product list older than this is read again before the photo opens.
const LINK_FRESH_MS = 600_000;

const frameOf = (list: ApiProductsResponse | null) => list?.frames?.find((f) => f.frame_presigned_url) ?? null;

/** button: null while there is no photo. rest: the photo when it is open, or that it could not be read. */
export function useShelfPhoto(now: Date): { button: React.ReactNode; rest: React.ReactNode } {
  const shelf = useShelf();
  const [photo, setPhoto] = useState<ApiShelfFrame | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  const open = async () => {
    setFailed(false);
    let latest = shelf.data;
    if (Date.now() - shelf.loadedAt > LINK_FRESH_MS) {
      setBusy(true);
      latest = await shelf.reload();
      setBusy(false);
      if (!latest) return setFailed(true);
    }
    setPhoto(frameOf(latest));
  };

  return {
    button: frameOf(shelf.data) && (
      <Button size={32} icon={Camera} busy={busy} data-shelf-photo onClick={() => void open()}>
        Shelf photo
      </Button>
    ),
    rest: (
      <>
        {failed && <LoadFailed what="The photo" onRetry={() => void open()} />}
        {photo?.frame_presigned_url && (
          <FrameView
            url={photo.frame_presigned_url}
            title="Shelf photo"
            takenAt={photo.capture_timestamp}
            now={now}
            facesBlurred={photo.faces_blurred}
            layers={frameLegend(photo.products)}
            legend
            onClose={() => setPhoto(null)}
            // only while the window is still open: it may have been closed during the read
            onRetry={() => void shelf.reload().then((latest) => latest && setPhoto((was) => was && frameOf(latest)))}
          />
        )}
      </>
    ),
  };
}
