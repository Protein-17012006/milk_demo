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
| `components/<page>/` | The screens: `home`, `reports` (Dashboard), `category` (Products), `label`, `model`, `settings`, `auth`, `landing` |
| `components/common`, `layout`, `ui` | Shared parts: frame viewer, CSV export, sidebar, skeletons |
| `lib/api.ts`, `lib/api-types.ts` | The API client and the shapes it returns |
| `lib/*-ui.ts`, `lib/label-studio.ts`, ... | What the screens compute and say, without React, each with a test beside it |
| `lib/config.ts` | API address and Cognito ids (public values) |

- The interface is in English. Categories and product pictures come from the SKU Master, not from a list in the code.
- No sample data: a page without data says so.
- This Next.js version differs from older ones; its guides are in `node_modules/next/dist/docs/`.
- Releasing: [../docs/runbook.md](../docs/runbook.md#website).
