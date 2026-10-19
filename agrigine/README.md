# Agrigine (the app)

The Next.js app: a globe of crop, drought, weather, soil, storm, insurance and satellite data for every county in the lower 48 states, 2000–2025, with reports, a Library of saved and shared things, farm models, and an MCP server for AI assistants. The repo-level [README](../README.md) explains the data and the models; this file is about running and deploying the app.

## Run it

You need Node.js 20.9 or newer and the data files in `public/data/` (1.7 GB, not in git): download the latest data release from GitHub and unzip it there, or build them with `python3 ../pipeline/build_app.py` after the pulls (see [pipeline/README.md](../pipeline/README.md)).

```bash
cd agrigine
npm install
npm run dev
```

Open http://localhost:3000. The pages are `/` Explore, `/reports`, `/predict`, `/library`, `/account` (profile) and `/data` (my farm data). Report, Predict and Library ask you to sign in.

For a production build: `npm run build && npm start` (serves `out/` on port 3123, the same files Pages serves).

## Deploy

The site is a static export on **Cloudflare Pages**; the MCP server is a **Cloudflare Worker**. Both free.

```bash
npx wrangler login        # once, opens a browser
npm run deploy            # build to out/ and upload it (and the data files) to Pages; only changed files are sent
npm run deploy:mcp        # deploy worker/ (the MCP server)
```

Accounts are a Supabase project; its URL and publishable key are in `lib/supabase.ts` (public by design, row-level security does the protecting). The Worker reads the same two values plus the site's URL from `worker/wrangler.jsonc`.

## The MCP server

`worker/src/` is a stateless MCP server (JSON-RPC over HTTP at `/mcp`). Fourteen tools: five on the public data, five that read a signed-in person's own account with a personal key from the Profile page, four that create and change reports and templates and share them with a key allowed to write.

```bash
claude mcp add --transport http agrigine https://agrigine-mcp.agrigine-mcp.workers.dev/mcp
claude mcp add --transport http agrigine https://agrigine-mcp.agrigine-mcp.workers.dev/mcp --header "Authorization: Bearer agk_…"
```

It reads `public/data/api/` (small per-county and per-state files) and calls the `mcp_*` functions in Supabase for account data. Tools are entries in `worker/src/tools.ts`; see [ARCHITECTURE.md](../ARCHITECTURE.md) → *The MCP server*.

## Where things are

| Path | What it does |
|---|---|
| `app/` | One route per page; `globals.css` holds every style |
| `components/Explorer.tsx`, `GlobeMap.tsx`, `LayersPanel.tsx`, `Timeline.tsx`, `SearchBox.tsx`, `SaveView.tsx` | Explore: state and camera, the deck.gl globe, layers / key / filters, the date dial, search, saving a view |
| `components/profile/` | County, state and outside-the-data profiles |
| `components/report/` | The report builder, the block registry (`blocks.tsx`), print charts, the template / saved-report picker |
| `components/library/` | The Library page: reports, templates, views, shared with you |
| `components/ShareDialog.tsx` | Sharing a report, template or view with another account |
| `components/predict/`, `components/account/` | Farm models; sign-in, profile, personal keys, farm data |
| `lib/metrics.ts` | Every map layer: how it reads the data, its key bands, its labels |
| `lib/data.ts`, `lib/daily.ts` | Loading the split data files: index, outlines, crops and county detail on demand; daily channels and per-county daily files |
| `lib/state.ts`, `lib/compute.ts` | Explore state, the shareable URL (layer, crop, date, filters, states, camera), colors and heights |
| `lib/account.ts`, `lib/supabase.ts` | Reports, templates, views, shares, farms, records, personal keys |
| `lib/report/` | Report settings format, templates, places, CSV |
| `worker/` | The MCP server (own `package.json`) |

Any Explore view is its URL, for example `/?county=19153&date=2012-07-15&crop=C&layer=anom&3d=1&where=anom:le:-10|wk:ge:4&states=IA,NE`; the Save view button keeps one in your Library.
