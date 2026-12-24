# The front page

What stands at `/`: a drawn shelf one can take things from, and what the site makes of it. A page of its own in plain html, css and three.js, not a
page of the Next.js app: a visitor gets no framework, and the page can be tested alone. `npm run build` lets Next.js write `out/`, then `build.mjs`
puts this page in the place of `out/index.html` and its files into `out/landing/`. Why it is like this:
[the design of 24/12/2026](../../docs/superpowers/specs/2026-12-24-landing-page-design.md).

```bash
npm run dev                          # builds this page once into public/landing/ (not in git), then http://localhost:3000
node landing/build.mjs --dev         # after a change here, beside a running `npm run dev`: then reload
npm run build                        # the whole site; the page needs landing/assets/
```

`assets/` (packs of shapes and pictures, still pictures, letters) is not in git yet. Without it the build stops and says so, and `npm run dev` runs
without this page. What is in there and where it comes from: [CREDITS.md](CREDITS.md).

## Where things are

One canvas, one renderer, one frame loop, one light. The page is a row of **places**; the scroll says which one is meant, `src/director.js` lets exactly
one have the say, and only the director writes view, light, colours and furniture.

| | |
|---|---|
| `index.html` | The words, one section per part. The head decides before the first paint: theme, logged in or not, back from another page |
| `src/entry.js` -> `src/main.js` | The small way in, there with the words; then the shelf: start, sizes, quality, the frame loop |
| `src/config.mjs` | `WITH_BOX`: whether there is a cardboard box to cover a product with ("Not in view"). Off: the still pictures in `assets/img/` have to be taken again, they show it |
| `src/places/place.js` | What a place is; every method is explained there. `shelf.js` (first screen, What changed), `how.js`, `people.js`, `closing.js`, `door.js` |
| `src/route.js`, `src/door-way.js` | The way to `/login/` and `/register/`, and back |
| `src/furniture.js`, `src/telephone.js`, `src/tall.js` | Counter, lamp, camera, cooler; the telephone beside the shelf; the picture that fills a phone's window |
| `src/hand/`, `src/scan/`, `src/opening/`, `src/paper/`, `src/film/`, `src/person/`, `src/evening/` | How goods move; the marks of a reading; the opening; the photos; the camera's flight and the drawn telephone's page; the shopkeeper; the evening. Plain sums, no page in them |
| `src/three/` | The picture: `stage.js`, `light.js`, `materials.js`, `glsl.js`, packs, steps of quality |
| `src/words.js`, `src/model.js` | Sentences several parts say; the four states |
| `src/css/` | One file per part |

## Rules

- The words are tested (`lib/landing-ui.test.ts`): no per cent, no quotes, no promise the system cannot keep. Numbers are only counts of the drawn shelf.
- Without a script, a graphics card or patience the page shows still pictures and works: every way in is a plain link.
- The theme is the site's (`milk-theme`, `lib/theme.ts`). The evening at the end of the page is not a choice and is never stored.
- `sessionStorage["door"]`: `night` or `day`, the light one stood in when one left for `/login/` or `/register/`. The real page reads and removes it.
- Whoever changes the words, sizes or places of log in or sign up (`components/auth`) changes `FORMS` in `src/door-way.js` and `src/css/door.css`, too.
- Nothing is asked of another host.
- Never `import * as THREE` in a place: it drags all of three.js into the first screen. No renderer, loop or `requestAnimationFrame` of your own.
- Things that appear for the first time later belong in `tryouts()` of their place: a first drawing holds Chrome for 0.1 to 0.2 s.
- Heights on a telephone come from `window.__high` and the classes `low` and `flat`, never from `innerHeight`: its bars come and go.
