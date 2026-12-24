// The last few camera photos this page has loaded, so a photo read ahead is there at once when its turn comes.

/** A photo and its real size, learnt from the image itself. */
export interface LoadedPhoto {
  url: string;
  w: number;
  h: number;
}

const KEPT = 8;
/** A photo's link lives 15 minutes; an older one is asked for again. */
const FRESH_MS = 10 * 60_000;

const held = new Map<string, { photo: LoadedPhoto; image: HTMLImageElement; at: number }>();
const coming = new Map<string, Promise<LoadedPhoto>>();

/** The link without its signature: the same photo is signed anew with every answer of the API. */
export const photoOf = (url: string): string => url.split("?")[0];

/** The photo when it is already here. */
export function heldPhoto(url: string): LoadedPhoto | null {
  const h = held.get(photoOf(url));
  return h && Date.now() - h.at < FRESH_MS ? h.photo : null;
}

/** Loads the photo, once however many ask; rejects when it cannot be loaded. */
export function readPhoto(url: string): Promise<LoadedPhoto> {
  const here = heldPhoto(url);
  if (here) return Promise.resolve(here);
  const asked = coming.get(url);
  if (asked) return asked;
  const read = new Promise<LoadedPhoto>((resolve, reject) => {
    const image = new Image();
    image.onload = () => {
      const photo = { url, w: image.naturalWidth, h: image.naturalHeight };
      held.delete(photoOf(url));
      held.set(photoOf(url), { photo, image, at: Date.now() });
      for (const oldest of [...held.keys()].slice(0, -KEPT)) held.delete(oldest);
      resolve(photo);
    };
    image.onerror = () => reject(new Error("photo"));
    image.src = url;
  }).finally(() => coming.delete(url));
  coming.set(url, read);
  return read;
}
