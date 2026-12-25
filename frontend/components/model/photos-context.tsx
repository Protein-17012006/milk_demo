"use client";

// The one way any part of the Model page opens the photo window: useOpenPhotos()(filter). ModelView holds the window.

import { createContext, useContext } from "react";
import type { PhotoFilter } from "@/lib/model-page";

export const PhotosContext = createContext<((filter: PhotoFilter) => void) | null>(null);

export function useOpenPhotos(): (filter: PhotoFilter) => void {
  const open = useContext(PhotosContext);
  if (!open) throw new Error("useOpenPhotos must be used inside the Model page");
  return open;
}
