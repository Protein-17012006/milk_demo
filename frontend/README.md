# Website

Next.js 16 (App Router), exported as static files (`output: "export"`) and served by Amplify. There is no server code:
every number comes from the REST API (`../backend/api`), after a Cognito sign-in.

```bash
npm ci
npm run dev                          # http://localhost:3000
npm test                             # lib/*.test.ts, with node's own test runner
npm run build && npx tsc --noEmit    # writes out/; tsc needs one build first
```

| Path | What |
|---|---|
| `app/` | Routes only: each page shows one component |
| `components/<page>/` | The screens: `home`, `reports` (Dashboard), `category`, `label`, `model`, `settings`, `auth`, `landing` |
| `components/ui` | What every screen is made of: `Page`, `Card`, `Button` (also underlined words), `Notice`, `Dialog`, `Field`, `StockState`, `Skeleton`, `WallSwitch` (light and dark) |
| `components/common` | What several pages show of a shelf: the reading line, the shelf card, a product row, a photo with outlines, Export; and the drawn shelf (`ShelfParts`: a unit, its bay, its number, the lamp; `news`: a new reading; `pointing`) |
| `components/layout` | The frame: the menu as a price rail with a lit tag (`Sidebar`, on a phone `BottomBar`), the panel of an account that waits for approval |
| `lib/api.ts`, `lib/api-types.ts` | The API client and the shapes it returns |
| `lib/*.ts` | What the screens compute and say, without React, each with a test beside it |
| `lib/time.ts`, `format.ts`, `reading-line.ts`, `team-work.ts` | The one way to write a time, a count, how old a reading is, and what waits for the team |
| `lib/use-*` | Hooks: the clock, the product list, one read of the API kept by its question |
| `lib/shelf-keeper.ts` | The rules of the one product list Home, Dashboard, Category and Settings share: read once a minute, gone with the account |
| `lib/config.ts` | API address and Cognito ids (public values) |

- The interface is in English. Categories and product pictures come from the SKU Master, not from a list in the code.
- No sample data: a page without data says so. A part that cannot be read says so by itself; the others stay.
- Take the shared parts, do not copy their classes. Text has five sizes (`text-note`, `body`, `title`, `page`, `number`), a page at
  most one orange button. `lib/look.test.ts` counts the copies left, most of them in the label studio: the numbers only go down.
- Logging in: `lib/auth.tsx` holds the session, `lib/cognito-retry.ts` limits every call to Cognito, `lib/auth-ui.ts` has the sentence for
  each refusal. A mistake there locks everybody out: try a change with the two check accounts before a release.
- Viewers (`datagent`) get fewer fields from the API than the team. Those fields are optional in `lib/api-types.ts`.
- The rules of every page: [the design of 23/12/2026](../docs/superpowers/specs/2026-12-23-website-tidy-design.md), section 3.
- This Next.js version differs from older ones; its guides are in `node_modules/next/dist/docs/`.
- Releasing: [../docs/runbook.md](../docs/runbook.md#website).
