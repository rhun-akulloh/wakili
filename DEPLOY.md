# Deploying Wakili on Render

This puts three things on Render, all described in `render.yaml` at the root of the repo:

| Name on Render | What it is | Plan | Cost per month |
| --- | --- | --- | --- |
| `wakili-api` | Django API and admin, with a 1 GB disk for profile photos | Starter | $7 + $0.25 for the disk |
| `wakili-db` | PostgreSQL database | Basic 256 MB | $6 |
| `wakili` | The React website | Static site | Free |

That comes to about **$13.25 a month**. Prices are from render.com/pricing (December 2026).

**Why not the free plan for the API?** On Render's free plan the API can't send email (ports 25, 465 and 587 are blocked), so nobody would get their sign-in code. It also has no disk, so uploaded photos would vanish on every restart. And it goes to sleep after 15 minutes, which cuts live messages and notifications. A free database is also deleted after 30 days.

---

## Before you start

1. **Merge the code into `main`.** Merge the notifications PR (`feat/notifications`) and the Render PR (`feat/render-deploy`) on GitHub. Render deploys from `main`.
2. **Get email (SMTP) details** so the app can send sign-in codes. Any provider works. Two easy options:
   - **Brevo** (free for 300 emails a day): sign up, open *SMTP & API*, and create an SMTP key.
     Host `smtp-relay.brevo.com`, port `587`, user = the login Brevo shows, password = the SMTP key.
   - **Gmail**: turn on 2-step verification, then create an *App password* (Google Account › Security › App passwords).
     Host `smtp.gmail.com`, port `587`, user = your Gmail address, password = the 16-letter app password.

   Also choose the "from" address, for example `Wakili <no-reply@yourdomain.com>`. With Brevo it must be a sender you verified there. With Gmail use your own Gmail address.

---

## Step 1: Create the Render account and connect GitHub

1. Go to https://dashboard.render.com and sign up (signing up with GitHub is easiest).
2. When Render asks for GitHub access, allow it to see the **`rhun-akulloh/wakili`** repository.

## Step 2: Create everything from the Blueprint

1. In the Render dashboard click **New +** › **Blueprint**.
2. Pick the **wakili** repository and the **main** branch. Render finds `render.yaml` and lists `wakili-db`, `wakili-api` and `wakili`.
3. Render asks for the values marked as secret. Fill them in like this:

   | Key | Service | Value |
   | --- | --- | --- |
   | `CORS_ALLOWED_ORIGINS` | wakili-api | `https://wakili.onrender.com` |
   | `EMAIL_HOST` | wakili-api | e.g. `smtp-relay.brevo.com` |
   | `EMAIL_HOST_USER` | wakili-api | your SMTP user |
   | `EMAIL_HOST_PASSWORD` | wakili-api | your SMTP key or app password |
   | `DEFAULT_FROM_EMAIL` | wakili-api | e.g. `Wakili <no-reply@yourdomain.com>` |
   | `VITE_API_URL` | wakili | `https://wakili-api.onrender.com/api` |

   Use no trailing slash on either address.
4. Click **Apply** (or **Deploy Blueprint**). Render creates the database first, then builds the API and the website. The first build takes about 5 to 10 minutes.

## Step 3: Check the addresses Render gave you

Open each service and look at the address under its name.

- If they are exactly `https://wakili-api.onrender.com` and `https://wakili.onrender.com`, you're done with this step.
- If Render added letters (for example `https://wakili-x7k2.onrender.com` because the name was taken), fix the two settings:
  1. **wakili-api** › **Environment** › set `CORS_ALLOWED_ORIGINS` to the website's real address › **Save changes**. The API restarts by itself.
  2. **wakili** › **Environment** › set `VITE_API_URL` to the API's real address plus `/api` › **Save changes**. Then click **Manual Deploy** › **Clear build cache & deploy**. The website reads this value when it is built, so it needs a fresh build.

## Step 4: Create your admin login

1. Open **wakili-api** › **Shell**.
2. Run:

   ```bash
   python manage.py createsuperuser
   ```

3. Enter your email and a password. You can now sign in at `https://wakili-api.onrender.com/admin/`.

## Step 5: Check that it works

1. Open `https://wakili-api.onrender.com/api/health/`. It should show `{"status": "ok"}`.
2. Open the website, create a client account and check that the 6-digit code arrives by email.
3. Create a lawyer account in another browser (or a private window) and approve it in the admin if it isn't verified automatically.
4. Send a request from the client, accept it as the lawyer and send a message. The bell should light up on the other side within a couple of seconds.
5. Upload a profile photo, then click **Manual Deploy** › **Restart service** on wakili-api. The photo should still be there.

---

## After setup

- **Updates deploy themselves.** Every push or merge to `main` rebuilds the API and the website. Database changes (migrations) run before the new version goes live.
- **Logs:** each service has a **Logs** tab. Look there first if something fails.
- **Backups:** paid Render Postgres plans keep daily backups. See **wakili-db** › **Recovery**.

## LSK automatic check on Render

The build installs a headless Chromium so the LSK register check can run on the server. If Chromium can't start on Render, or `online.lsk.or.ke` refuses Render's servers, the check records an error. The lawyer then stays **pending** until you approve them by hand in the admin, so nothing breaks. The logs show what happened. To switch the automatic check off, set `LSK_AUTO_CHECK` to `0` on **wakili-api** › **Environment**.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| The website says it can't reach the server, or the browser console shows a CORS error | `CORS_ALLOWED_ORIGINS` on wakili-api must match the website's address exactly: `https`, no trailing slash. |
| Pages other than the home page show "Not Found" after a refresh | The website needs the rewrite rule from `render.yaml` (`/*` to `/index.html`). See **wakili** › **Redirects/Rewrites**. |
| No sign-in code arrives, or signup says "We could not send the verification email" | Check the wakili-api **Logs** for the SMTP error (search for `Could not send email`). To test email on its own, open **wakili-api** › **Shell** and run `python manage.py sendtestemail you@example.com`: it prints the exact error. With Brevo, `EMAIL_HOST_USER` is the SMTP login shown on Brevo's *SMTP & API* page (it looks like `123abc@smtp-brevo.com`, not your own email), `EMAIL_HOST_PASSWORD` is an SMTP key (not an API key), and the "from" address must be a verified sender. Render's free plan blocks email ports, so the API must be on a paid plan. |
| The website still calls the old API address | Change `VITE_API_URL`, then **Clear build cache & deploy** the website. |
| Admin page has no styling | The build runs `collectstatic`. Check the build log for errors in that step. |

## Optional: your own domain

On each service open **Settings** › **Custom Domains** and add your domain (for example `wakili.co.ke` for the website and `api.wakili.co.ke` for the API). Follow the DNS steps Render shows. Then update `CORS_ALLOWED_ORIGINS` and `VITE_API_URL` to the new addresses, and add the API domain to `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` (as `https://api.wakili.co.ke`) on wakili-api.
