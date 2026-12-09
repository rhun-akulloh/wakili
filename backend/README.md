# Wakili backend

The backend for Wakili: a Django + Django REST Framework JSON API for a React frontend, with Django admin for the team.

## What's in version one

- **Accounts:** clients and lawyers sign up with email and password. Every login is finished with a 6-digit code (OTP) sent by email. Tokens (JWT) are only issued after the code is entered.
- **Lawyer profiles:** photo, year of admission to the bar, LSK number, specialities, areas of practice, pro bono services, county and town, verification status, public count of active cases, average rating.
- **Verification:** lawyers start as *pending*. An admin checks them on the Law Society of Kenya portal and approves or rejects them in Django admin. The lawyer gets an email. Only verified lawyers appear in search.
- **Search:** by speciality and location (county or town), plus pro bono and name.
- **Booking:** a client sends a request to a lawyer; the lawyer accepts or declines. Case details are only visible to that client and lawyer.
- **Messaging:** only on accepted cases. Send with a normal POST; receive in real time with server-sent events (SSE) that read from the database. No websockets.
- **Reviews:** once the lawyer marks a case complete, the client and lawyer can each review the other once. Lawyer ratings show on their public profile.
- No payments yet.

## Setup

Requires Python 3.12 or newer. Run every command below from the `backend/` folder.

```bash
git clone https://github.com/rhun-akulloh/wakili.git
cd wakili/backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
python manage.py migrate
python manage.py createsuperuser   # your admin login
python manage.py runserver
```

- API: http://localhost:8000/api/
- Admin: http://localhost:8000/admin/

In development (`DJANGO_DEBUG=1`) the OTP emails are **printed in the terminal** where the server runs, so you can copy the code from there.

`runserver` runs as an ASGI server (through Daphne), which the live message stream needs.

### Run the tests

```bash
python manage.py test
```

## Production notes

- Set `DJANGO_DEBUG=0`, a long random `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DATABASE_URL` (PostgreSQL recommended) and the SMTP `EMAIL_*` settings. See `.env.example` for every variable.
- Run under an **ASGI** server so the message stream does not tie up a worker per open connection:

  ```bash
  python manage.py collectstatic --noinput
  python manage.py migrate
  uvicorn config.asgi:application --host 0.0.0.0 --port 8000 --workers 2
  ```

- If you put nginx in front, turn off buffering for `/api/cases/*/messages/stream/` (the response already sends `X-Accel-Buffering: no`).
- Uploaded photos are saved to `MEDIA_ROOT` on disk. Serve that folder from your web server or move to cloud storage later.

## API overview

All endpoints are under `/api/`. Send `Authorization: Bearer <access token>` unless marked public.

### Auth

| Method | Path | Notes |
| --- | --- | --- |
| POST | `auth/register/` | Public. `email, password, first_name, last_name, phone_number, role` (`client` or `lawyer`). Emails a code and returns `challenge_id`. |
| POST | `auth/login/` | Public. `email, password`. Emails a code and returns `challenge_id`. |
| POST | `auth/otp/verify/` | Public. `challenge_id, code`. Returns `access`, `refresh` and `user`. |
| POST | `auth/otp/resend/` | Public. `challenge_id`. 60-second wait between sends, at most 3 resends. |
| POST | `auth/token/refresh/` | Public. `refresh`. Returns a new access token (and a new refresh token). |
| POST | `auth/logout/` | `refresh`. Revokes the refresh token. |
| GET, PATCH | `me/` | Your account. Upload a photo by sending `photo` as multipart form data (max 5 MB). |

Codes expire after 10 minutes and allow 5 wrong tries. Codes are stored hashed.

### Lawyers

| Method | Path | Notes |
| --- | --- | --- |
| GET | `lawyers/` | Public search of verified lawyers. Filters: `speciality` (slug), `practice_area` (slug), `county`, `town`, `location` (county or town), `pro_bono=true`, `q` (name). Sort: `ordering=-average_rating`. |
| GET | `lawyers/<id>/` | Public profile. |
| GET | `lawyers/<id>/reviews/` | Public reviews of the lawyer. |
| GET, PATCH | `lawyers/me/` | Lawyers only. Edit your profile. LSK number and admission year are locked once verified. |
| POST | `lawyers/lsk-lookup/` | Public. `{"lsk_number": "P.105/1234/15"}` looks the number up on the LSK register and returns the name and status found. Cached, limited to `LSK_LOOKUP_PER_HOUR` per address. |
| POST | `lawyers/me/request-verification/` | Lawyers only. Submit saved LSK details for checking. Starts the LSK register check. Once a day while pending. |
| GET | `legal-fields/` | Public. The list of specialities and practice areas (managed in admin). |
| GET | `counties/` | Public. Kenya's 47 counties. |

### Cases (booking)

| Method | Path | Who |
| --- | --- | --- |
| GET | `cases/` | Your cases. Filter `?status=` and `?role=client` or `?role=lawyer`. |
| POST | `cases/` | Client. `lawyer_profile_id, subject, description, legal_field`. |
| GET | `cases/<id>/` | Client or lawyer on the case. |
| PATCH | `cases/<id>/` | Lawyer. Update `status_note` on an active case. |
| POST | `cases/<id>/accept/` | Lawyer, while pending. |
| POST | `cases/<id>/decline/` | Lawyer, while pending. Optional `reason`. |
| POST | `cases/<id>/cancel/` | Client, while pending. |
| POST | `cases/<id>/complete/` | Lawyer, on an accepted case. Unlocks reviews. |

Status flow: `pending → accepted → completed`, or `pending → declined / cancelled`.

### Messages

| Method | Path | Notes |
| --- | --- | --- |
| GET | `cases/<id>/messages/` | History. `?after=<message id>` for newer only. |
| POST | `cases/<id>/messages/` | `body`. Only while the case is accepted. |
| POST | `cases/<id>/messages/read/` | Marks the other person's messages as read. |
| GET | `cases/<id>/messages/stream/` | Server-sent events. |

Using the stream from React:

```js
const source = new EventSource(`/api/cases/${caseId}/messages/stream/?token=${accessToken}`);
source.addEventListener("message", (e) => addMessage(JSON.parse(e.data)));
```

The browser's `EventSource` can't send headers, so the stream accepts the access token as `?token=`. The server closes each stream after 5 minutes; the browser reconnects on its own and sends `Last-Event-ID`, so no messages are missed. When the access token expires, refresh it and open a new `EventSource`.

### Reviews

| Method | Path | Notes |
| --- | --- | --- |
| GET, POST | `cases/<id>/reviews/` | Client or lawyer on a completed case. `rating` (1 to 5) and `comment`. One review each. |
| GET | `reviews/` | Reviews you wrote or received. `?direction=written` or `received`. |

## Admin tasks

- **LSK register check:** right after a new lawyer confirms their email code (and whenever they change their admission number or year, or press Request verification), a background worker searches their P.105 admission number on the public LSK search page with headless Chromium (`pip install -r requirements.txt` then `playwright install chromium`). A clean match (number found, name agrees, status Active) is verified automatically; Struck Off or Suspended is rejected. Everything else, including any failure, stays pending with the evidence shown in admin under *LSK register check*. Switch off with `LSK_AUTO_CHECK=0`, or keep the check but decide by hand with `LSK_AUTO_APPROVE=0`. Try a lookup with `python manage.py check_lsk --search "P.105/1234/10"`; run the queue from a scheduler with `python manage.py check_lsk`. The page selectors live in `apps/lawyers/lsk_register.py`, with sample pages in `apps/lawyers/tests/lsk_pages/`.
- **Verify lawyers:** Admin → Lawyer profiles → filter by *Pending*. Check the name and LSK number on the LSK portal, then use the *Mark selected lawyers as verified* action, or open the profile and change the status. To reject, write a note first; it's emailed to the lawyer.
- **Specialities list:** Admin → Legal fields. A starter list of common Kenyan practice fields is added by the migrations.

## Folder layout

```
manage.py        run commands from this folder
config/          settings, URLs, ASGI/WSGI
apps/accounts/   custom user (email login), OTP, auth endpoints
apps/lawyers/    lawyer profiles, legal fields, search, admin verification
apps/bookings/   case requests and their status
apps/messaging/  messages and the event stream
apps/reviews/    two-way reviews
apps/core/       shared test helpers
```
