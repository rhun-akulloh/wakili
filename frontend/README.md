# Wakili frontend

React app for Wakili, built with Vite, React Router and Tailwind CSS v4. It talks to the Django API in `../backend`.

## Setup

Requires Node.js 20 or newer. Run every command from the `frontend/` folder.

```bash
npm install
cp .env.example .env      # Windows: copy .env.example .env
npm run dev
```

Open http://localhost:5173. Start the backend first (see `../backend/README.md`); its default CORS settings already allow this address.

### Environment

| Variable | Example | Notes |
| --- | --- | --- |
| `VITE_API_URL` | `http://localhost:8000/api` | Base URL of the API, including `/api`. |

### Scripts

- `npm run dev` starts the dev server.
- `npm run build` type-checks and builds to `dist/`.
- `npm run lint` runs oxlint.

## Deploying on Vercel

1. Import the repository in Vercel and set **Root Directory** to `frontend`.
2. Framework preset: Vite (build `npm run build`, output `dist`).
3. Add `VITE_API_URL` pointing to the live API, e.g. `https://api.example.com/api`.
4. On the backend, add the Vercel domain to `CORS_ALLOWED_ORIGINS`.

`vercel.json` sends every path to `index.html` so deep links such as `/lawyers/3` work.

## Screens

| Path | Screen |
| --- | --- |
| `/` | Landing page with search and featured advocates |
| `/register`, `/signin` | Registration (client or advocate) and sign-in, both finished with an emailed 6-digit code |
| `/lawyers` | Search by speciality, county, name and pro bono |
| `/lawyers/:id` | Advocate profile, reviews and private request form |
| `/dashboard` | Client or advocate dashboard: requests, cases, messages, profile |
| `/messages/:caseId` | Case view and live messaging |
| `/cases/:caseId/review` | Review the other party after a case is completed |

## How it works

- **Auth:** tokens from `auth/otp/verify/` are kept in `localStorage` ("Keep me signed in") or `sessionStorage`. On a 401 the app refreshes the access token once and retries (`src/lib/api.ts`).
- **Advocate sign-up:** LSK number, admission year, primary speciality and photo are collected on the sign-up form and saved right after the code is verified.
- **Messaging:** history comes from `cases/<id>/messages/`, new messages arrive over server-sent events from `cases/<id>/messages/stream/?token=…`. If the stream is refused (expired token) the app refreshes the token and reopens from the last message id (`src/lib/useMessages.ts`).

## Folder layout

```
src/lib/          API client, auth context, hooks, types
src/components/   header, footer, search bar, cards, shared bits
src/pages/        one file per screen
src/index.css     design tokens and styles
```
