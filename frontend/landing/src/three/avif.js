// Two kinds of every pack lie on the server: with AVIF pictures (about half the weight) and with WebP. Which one this browser gets is asked once, with a picture of 331 bytes, by entry.js while main.js is on its way.
// Not later: the first canvas of a page has to say hello to the graphics process, and once that one translates the programs of the shelf, the page would stand still until it has time for us (0.2 s).
// The picture is made like all the others (8 bits, 4:4:4, full range) and holds four known colours. A browser that reads it with other colours counts as one that cannot read it: a label in a wrong red is worse than 300 KB.
const FOUR = "AAAAIGZ0eXBhdmlmAAAAAGF2aWZtaWYxbWlhZk1BMUEAAAD5bWV0YQAAAAAAAAAvaGRscgAAAAAAAAAAcGljdAAAAAAAAAAAAAAAAFBpY3R1cmVIYW5kbGVyAAAAAA5waXRtAAAAAAABAAAAHmlsb2MAAAAARAAAAQABAAAAAQAAASEAAAAqAAAA"
  + "KGlpbmYAAAAAAAEAAAAaaW5mZQIAAAAAAQAAYXYwMUNvbG9yAAAAAGppcHJwAAAAS2lwY28AAAAUaXNwZQAAAAAAAAAQAAAAEAAAABBwaXhpAAAAAAMICAgAAAAMYXYxQ4EgAAAAAAATY29scm5jbHgAAQANAAaAAAAAF2lwbWEAAAAAAAAAAQABBAEC"
  + "gwQAAAAybWRhdAoIOAz/+0BDQaQyHkVAAAASAAAQp8N0q4wfPGhFWSmRJlquvmf7yV8QgQ==";
const COLOURS = [[4, 4, 200, 32, 40], [12, 4, 240, 200, 24], [4, 12, 24, 64, 168], [12, 12, 236, 232, 228]],
  NEAR = 6; // steps of 255; a wrong range or matrix is off by 10 and more

async function ask() {
  try {
    const im = await createImageBitmap(new Blob([Uint8Array.from(atob(FOUR), (c) => c.charCodeAt(0))], { type: "image/avif" }), { premultiplyAlpha: "none", colorSpaceConversion: "none" });
    const c = Object.assign(document.createElement("canvas"), { width: 16, height: 16 }).getContext("2d", { willReadFrequently: true });
    c.drawImage(im, 0, 0);
    im.close?.();
    const px = c.getImageData(0, 0, 16, 16).data;
    return COLOURS.every(([x, y, ...rgb]) => rgb.every((v, e) => Math.abs(px[(y * 16 + x) * 4 + e] - v) <= NEAR));
  } catch { return false; }
}
// What stands behind the name of a pack for this browser: "-avif" or nothing.
export const kind = async () => (window.__packs && (await ask()) ? "-avif" : "");
