# Putting the app online

**Done on Dec 29, 2026.** On Dec 31 the AI was changed from Gemini to Cloudflare, because Google's free tier may not be used for an app offered to people in the EEA, Switzerland or the UK.

Do the parts in order. Website buttons change over time, so a label may differ a little. Never put a password or key in Git, a chat or a screenshot.

| Part | Service | Cost |
|---|---|---|
| Code and automatic tests | GitHub | Free |
| Logins and database | Supabase | Free plan. It may pause after about a week without use; you can wake it on their website |
| Backend | Render | Free plan. It sleeps after 15 minutes without use, and waking takes about a minute |
| Web page | Cloudflare | Free plan |
| AI answers | Cloudflare Workers AI | Free allowance of 10,000 "neurons" a day, about 75 questions |

## 1. GitHub

1. Create an account and an empty repository called `onboarding-assistant`.
2. Push this folder to it. The folder with `render.yaml` must be the top of the repository.
3. Open **Actions** and wait for a green tick. This is also the first real test of the Docker image.

## 2. Supabase

1. Create a project in an EU region. Save the database password in a password manager.
2. Under **Authentication**, turn **off** new sign-ups. Otherwise strangers could create accounts.
3. Under **JWT keys**, check that the current signing key is ES256 or RS256, not the old shared secret.
4. Choose **Connect > Session pooler** and copy the address. Create the file `backend/.env.online` with one line, using your real password in the address:

   ```
   ADMIN_DATABASE_URL=postgresql://postgres.YOURPROJECT:PASSWORD@...pooler.supabase.com:5432/postgres
   ```

   If the password has special characters, they must be written in URL form. A long password of only letters and numbers avoids this.
5. In `backend`, run `python scripts/setup_online.py`. It makes the tables and rules, loads the documents, and writes `APP_DATABASE_URL` into the same file.
6. Under **Authentication > Users**, add a manager account and one account per tester. Then give each a role:

   ```powershell
   python scripts/set_role.py --online tester1@example.com "Tester 1" employee
   ```

## 3. AI service

In the Cloudflare dashboard, open **Workers AI > Use REST API**. Create a Workers AI API token and copy the Account ID. Make a separate token for the live app, so you can replace it without touching your own computer.

To use Gemini instead, turn on billing in Google AI Studio first if anyone in the EEA, Switzerland or the UK will use the app, and set a low monthly spending limit.

## 4. Render

1. Choose **New > Blueprint** and pick the GitHub repository. Render reads `render.yaml`.
2. Fill in:
   - `SUPABASE_URL`: `https://YOURPROJECT.supabase.co`
   - `APP_DATABASE_URL`: from `backend/.env.online`. **Not** the admin address, which skips every rule
   - `AI_PROVIDER`: `cloudflare`
   - `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN`: from part 3
   - `GEMINI_API_KEY`: only needed if you choose `gemini`
   - `WEB_ORIGIN`: `https://example.invalid` for now
3. When it is live, open `/api/health` at its address. It should say `"ok":true`, and which AI service is used.

## 5. Cloudflare

1. Under **Workers & Pages**, create an application from the GitHub repository.
2. Root directory `frontend`, build command `npm run build`, deploy command `npx wrangler deploy`.
3. Add the three build variables from `frontend/.env.example`, with your own addresses and Supabase's **publishable** key. These are public. Never use the secret key here.
4. Copy the website's address into `WEB_ORIGIN` on Render. No `/` at the end.

## 6. Check it

```powershell
python scripts/check_online.py https://YOUR-BACKEND.onrender.com https://YOUR-SITE.workers.dev https://YOURPROJECT.supabase.co sb_publishable_...
```

Every line must say OK. Then sign in as an employee and ask "How much do shift leaders earn per hour?". It must not answer. Sign in as the manager, and it must.

## If something goes wrong

- **Stop all costs:** delete the Workers AI token in the Cloudflare dashboard. The app then shows an error instead of answers.
- **A key or password leaked:** replace it at the service, then update it on Render.
- **The page says "No connection":** `WEB_ORIGIN` on Render probably differs from the website's address.
- **Limits:** 30 questions per person and 75 in total each day. Change them on Render.
- **Bad or missing AI answers after a change:** set `AI_PROVIDER` on Render back to the service that worked.
