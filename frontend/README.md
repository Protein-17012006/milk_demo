# Website

Next.js 16 (App Router), exported as static files (`output: "export"`) and served by Amplify. There is no server code:
every number comes from the REST API (`../backend/api`), after a Cognito sign-in.

```bash
npm ci
npm run dev                          # http://localhost:3000
npm test                             # lib/*.test.ts, with node's own test runner
npm run build && npx tsc --noEmit    # writes out/: Next.js, the names of its prefetch files, landing/build.mjs; tsc needs one build first
```

| Path | What |
|---|---|
| `app/` | Routes only: each page shows one component |
| `landing/` | The front page `/`, a page of its own without React: [its README](landing/README.md). `app/page.tsx` only stands in for it during `npm run dev` |
| `components/<page>/` | The screens: `home`, `reports` (Dashboard), `category`, `label`, `model`, `settings`, `auth` |
| `components/ui` | What every screen is made of: `Page`, `Card`, `Button` (also underlined words), `Notice`, `Dialog`, `Field`, `StockState`, `Skeleton` |
| `components/common` | What several pages show of a shelf: the reading line, the shelf's list, a product row, a photo with outlines, Export; `news`: how a new reading comes into the list |
| `components/layout` | The frame: sidebar, the phone's bottom bar, the way past the menu, the panel of an account that waits for approval |
| `lib/api.ts`, `lib/api-types.ts` | The API client and the shapes it returns |
| `components/model`, `lib/model-*.ts` | The Model page. `ModelView` reads `GET /model/page` and holds the photo window (`GET /model/photos`); each block has its sentences and sums in a `lib/model-*.ts` of its own. Why: [the design of 25/12/2026](../docs/superpowers/specs/2026-12-25-model-page-design.md) |
| `lib/*.ts` | What the screens compute and say, without React, each with a test beside it |
| `lib/time.ts`, `format.ts`, `reading-line.ts`, `team-work.ts` | The one way to write a time, a count, how old a reading is, and what waits for the team |
| `lib/use-*` | Hooks: the clock, the product list, one read of the API kept by its question |
| `lib/shelf-keeper.ts` | The rules of the one product list Home, Dashboard, Category, Label and Settings share: read once a minute, gone with the account |
| `lib/config.ts` | API address and Cognito ids (public values) |

- The interface is in English. Categories and product pictures come from the SKU Master, not from a list in the code.
- A link to `/` is a plain `<a href="/">`: the front page is not part of the app, `next/link` would not load it.
- No sample data: a page without data says so. A part that cannot be read says so by itself; the others stay.
- Take the shared parts, do not copy their classes. Text has five sizes (`text-note`, `body`, `title`, `page`, `number`), a page at
  most one orange button. `lib/look.test.ts` counts the copies left (none of a text size, none of an orange mark): the numbers only go
  down.
- Log in and sign up look like the end of the front page: `components/auth/door.css` (everything under `.door`, no other page is touched), and
  `lib/door.ts` with the light a visitor brings along from `/`. Their words, sizes and places are drawn once more in `landing/src/door-way.js`.
- Logging in: `lib/auth.tsx` holds the session, `lib/cognito-retry.ts` limits every call to Cognito, `lib/auth-ui.ts` has the sentence for
  each refusal. A mistake there locks everybody out: try a change with the two check accounts before a release.
- The team's work stands on Label and nowhere else, with what an answer is for; Home says what waits, the Dashboard and Category are for
  looking. Which alerts are asked about, in which order and until when: `lib/alert-goal.ts`.
- Viewers (`datagent`) get fewer fields from the API than the team. Those fields are optional in `lib/api-types.ts`.
- The rules of every page: [the design of 23/12/2026](../docs/superpowers/specs/2026-12-23-website-tidy-design.md), section 3.
- This Next.js version differs from older ones; its guides are in `node_modules/next/dist/docs/`.
- Releasing: [../docs/runbook.md](../docs/runbook.md#website).
