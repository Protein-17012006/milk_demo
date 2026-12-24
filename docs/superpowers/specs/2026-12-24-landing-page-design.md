# The front page: a drawn shelf one can take things from

24/12/2026. Approved by the owner as a running page, then built into the site. Where things are and the rules for changing
them: [frontend/landing/README.md](../../../frontend/landing/README.md).

## What a visitor sees

One shop, one light, one scroll. Everything is drawn; the page says so.

1. **The first screen.** A shelf with six products beside the title. Whoever takes something sees what the system does: a
   while later the camera reads the shelf, the numbers in the list change, `Low` and `Out of stock` appear. A cardboard box can be
   put over a product: `Not in view`, no guess.
2. **What changed.** Every reading that found something new leaves a photo with its time.
3. **How it works.** Into the camera, what the software counts in its photo, the result on a telephone. Three steps.
4. **People in the picture.** A shopkeeper whose head is already blurred, and the sentence of 23/12 word for word.
5. **The closing.** The shutter comes down with the scroll, the telephone is the last light, and there stands `Log in`.

## Why a page of its own, not a page of the app

- The page needs no framework: a visitor is spared about 400 KB of scripts before the first word.
- The approved page and the built one are the same files, so the comparison between them is a comparison of pictures.
- It lies in front of the app: `npm run build` lets Next.js write `out/`, then `landing/build.mjs` replaces `out/index.html` and adds
  `out/landing/`. The release script does not know the difference.
- The price: two sets of css for the words of the log in page (below), and links from the app to `/` have to be full loads.

## How it hangs together with the site

- **Theme.** Same key and rule as `lib/theme.ts`. The wall switch stores the choice. The evening of the closing is not a choice.
- **Logged in already.** Every `Log in` is `Open the Dashboard`, from the first paint: the head looks for the key in which the Cognito
  library keeps the last user, without loading the library. The Dashboard decides whether the session still holds.
- **The way to `/login/` and `/register/`.** Plain links. With the shelf alive the picture first goes to the place it has behind the real form
  (0.55 s by day, 0.9 s at most), the words are drawn in the places of the real ones, and then the real page opens. Its text, scripts and picture
  have been fetched before. If they have not, or with less movement, a weak machine, no shelf, or a key pressed meanwhile: at once.
- **The light goes along.** `sessionStorage["door"]`, `night` or `day`, read and removed by the real page before its first paint.
- **Back.** One stands where one was, without an opening, from the browser's page cache or loaded anew.
- **Old addresses.** `/#login`, `/#register`, `/#forgot` lead to the real pages.
- **Machines that cannot draw it** get still pictures and the same words. Without a script the page can be read and every link works.

## The box is one constant

`WITH_BOX` in `landing/src/config.mjs`. Off: no box, no button, no sentence about it, and the last product stands across its end of the shelf.
The still pictures show the box and have to be taken again before it is switched off for good.

## What it replaces

Section 4.8 of [the design of 23/12](2026-12-23-website-tidy-design.md) for `/`: the short page made of cards. What that section asks of the words still
holds and is tested (`frontend/lib/landing-ui.test.ts`): no per cent, no quotes, no promise that every face is blurred, the four states in their
order, three steps. New are the counts of the drawn shelf and one sentence about the pilot. Its section 5 (sizes of text, one orange button) does not count for `/`.

## Left out

- A form inside the front page, as the study had it: two places to log in are two places to keep safe.
- Prerendering `/login/`: the page would have decided about its light before the visitor has.
- Counting visitors, pictures of a real shop, any request to another host.
