# Deploying SpendWise for free

This guide puts SpendWise on the internet with a public link you can put on your resume. Everything here uses free plans, and none of them ask for a credit card at the time of writing.

| Piece | Where it runs | Free plan limits |
|---|---|---|
| Frontend (React) | Render static site | Always on |
| Backend (FastAPI, Docker) | Render free web service | Sleeps after 15 minutes with no visitors, then takes about a minute to wake up. 750 free hours a month, 512 MB of memory. |
| Database (Postgres) | Neon free plan | 1 GB of storage per project, and it doesn't expire |
| AI features (Google Gemini) | Google AI Studio free tier | Free API key with no card needed. Limited requests per minute and per day. The app works fully without it. |

Why not use Render's own database? Render's free Postgres is deleted 30 days after you create it. Neon's free database stays.

Plan on about 30–45 minutes the first time.

---

## Step 1: Put the code on GitHub

Render deploys straight from a GitHub repository, so the code has to be there first.

1. Create an account at <https://github.com> if you don't have one.
2. Click **+ → New repository**. Name it `spendwise`, leave it **Public** so recruiters can see the code, and don't tick any of the "Add README / .gitignore / license" boxes. Click **Create repository**.
3. In a terminal in the project folder, the one containing `docker-compose.yml`, run:

   ```bash
   git init
   git add .
   git commit -m "SpendWise: full-stack personal finance app"
   git branch -M main
   git remote add origin https://github.com/<your-username>/spendwise.git
   git push -u origin main
   ```

   If `git push` asks for a password, GitHub needs a **personal access token** instead of your account password. Create one under **Settings → Developer settings → Personal access tokens → Tokens (classic)** with the `repo` scope, then paste it as the password.

4. Refresh the GitHub page and your files should be there. Open the **Actions** tab to watch the CI pipeline run the tests. A green tick means everything passed.

> `.env` is listed in `.gitignore`, so your local secrets are never uploaded. Keep it that way.

## Step 2: Create the database on Neon

> **Already done with the Neon CLI?** If you ran `neon init` in this repo (see `.neon`), the project is linked and `.env` contains `DATABASE_URL_UNPOOLED`. That direct, non-pooled connection string is the one to paste into Render in Step 3. Skip to Step 3, and never commit `.env`.

1. Go to <https://neon.com> and sign up. "Continue with GitHub" is the quickest.
2. Create a project:
   - **Name:** `spendwise`
   - **Postgres version:** the default is fine
   - **Region:** pick the one closest to you, and the same area you'll choose on Render (for example Singapore for India).
3. On the project dashboard click **Connect**. In the dialog:
   - Turn **Connection pooling off**, so you get a direct connection, which is the most reliable choice for database migrations.
   - Copy the connection string. It looks like this:

     ```
     postgresql://neondb_owner:AbC123xyz@ep-cool-name-123456.ap-southeast-1.aws.neon.tech/neondb?sslmode=require
     ```

   Keep it somewhere private for the next step. It contains your database password.

You don't need to create any tables. The backend does that by itself on startup, using Alembic migrations.

## Step 3: Deploy on Render with the Blueprint

The file `render.yaml` in this repo is a **Blueprint**: it tells Render exactly what to build, so you don't have to configure each service by hand.

1. Go to <https://render.com> and sign up with **GitHub**.
2. In the dashboard click **New + → Blueprint**.
3. Connect your GitHub account if asked, and select the `spendwise` repository.
4. Render reads `render.yaml` and shows two services, `spendwise-api` and `spendwise`. It then asks for the values marked as secret:
   - **DATABASE_URL:** paste the Neon connection string from Step 2.
   - **GEMINI_API_KEY:** paste your free Gemini key (see Step 6), or leave it empty for now.
5. Click **Apply**. Render starts building both services. The backend Docker build takes about 5–10 minutes the first time, and you can watch it in each service's **Logs** tab.
6. When both services show **Live**, open the **`spendwise`** static site and click its URL, something like `https://spendwise.onrender.com`. That's your app.

### Check the backend address (important)

The frontend forwards every `/api/...` request to the backend. `render.yaml` assumes the backend's address is `https://spendwise-api.onrender.com`. If someone else already uses that name, Render adds a suffix, for example `spendwise-api-x7k2.onrender.com`.

1. Open the **spendwise-api** service and look at its URL at the top.
2. If the URL is different, open `render.yaml` and change the `destination` under `routes`:

   ```yaml
   destination: https://spendwise-api-x7k2.onrender.com/api/*
   ```

   Then commit and push. Render redeploys automatically:

   ```bash
   git commit -am "Point frontend at my backend URL" && git push
   ```

3. Check that it works: open `https://<your-static-site>.onrender.com/api/health`. You should see:

   ```json
   {"status":"ok","database":"connected","cache":"disabled","ai":"disabled"}
   ```

   `cache: disabled` is expected, because the free deployment runs without Redis.

## Step 4: Try it

- Click **Explore the demo account** on the sign-in page. The demo account is rebuilt with fresh data each time the backend starts (`SEED_DEMO=reset`), so visitors can play with it without breaking it for the next person.
- Or create your own account and import a CSV or PDF statement.

**The first visit after a quiet period is slow.** A free backend goes to sleep after 15 minutes without traffic, and waking it takes about a minute. Later requests are fast. If you're sending the link to a recruiter, open it yourself a minute beforehand.

## Step 5: Updating the live site

Every `git push` to `main` redeploys automatically:

```bash
git add .
git commit -m "Describe your change"
git push
```

## Step 6 (optional): Turn on the AI features (free)

"Ask SpendWise" and "Categorise with AI" use Google Gemini. Its free tier is enough for a portfolio demo.

1. Go to <https://aistudio.google.com/apikey> and sign in with a Google account.
2. Click **Create API key**, then copy the key. It starts with `AIza…`. Treat it like a password and never commit it to GitHub.
3. On Render, open **spendwise-api → Environment**, set `GEMINI_API_KEY` to the key, and save. The service restarts.
4. Open the **Insights** page and ask something like "Where can I cut back this month?"

Things to know about the free tier:

- **Rate limits.** The free tier allows only a limited number of requests per minute and per day. If many visitors use the AI at once, they'll see "The AI free-tier quota is used up for now". It recovers by itself. You can see your exact limits at <https://aistudio.google.com/rate-limit>.
- **Privacy.** On the free tier, Google may use what you send to improve its products. "Ask SpendWise" sends only monthly totals, and "Categorise with AI" sends merchant names and descriptions. Use the demo data, or don't enable AI for real statements.
- **Choosing the model.** The default `AI_MODEL` is `gemini-3.5-flash-lite`, Google's recommended low-cost model. To try another free model, such as `gemini-4-hydrogen`, set `AI_MODEL` on the backend. If a model name stops working, the app reports that the model isn't available. Pick a current one from <https://ai.google.dev/gemini-api/docs/models>.
- **Don't link a billing account to the project** if you want to stay on the free tier for certain.

Without a key, the app shows a short "AI is turned off on this server" message and everything else works.

## Optional: run the end-to-end tests against your live site

The Playwright tests can check the real deployment. They create a few throwaway `e2e-…@example.com` accounts in your database.

```bash
cd frontend
npx playwright install chromium      # first time only
E2E_BASE_URL=https://spendwise.onrender.com npm run e2e
```

Wake the backend first by opening the site, otherwise the first test may time out.

---

## Troubleshooting

| What you see | What it usually means and what to do |
|---|---|
| The sign-in page spins for a long time | The backend is waking up. Wait about a minute and refresh. |
| `/api/health` returns 404 or an HTML page | The rewrite `destination` doesn't match your backend URL. See "Check the backend address" in Step 3. |
| Backend logs show `password authentication failed` or `could not translate host name` | `DATABASE_URL` is wrong. Copy it again from Neon (**Connect**) and update it under **spendwise-api → Environment**. |
| Backend logs show `Set a strong SECRET_KEY` | `SECRET_KEY` is missing. The Blueprint generates it, so re-sync the Blueprint or add a long random value by hand. |
| `Too many login attempts` | The login rate limit was hit. Raise `LOGIN_RATE_LIMIT_PER_MINUTE` on the backend. |
| Service shows **Suspended** near the end of the month | The 750 free hours ran out. They reset on the 1st. |
| Backend restarts with "out of memory" | Make sure `WEB_CONCURRENCY` is `1`. |

### Fallback if the `/api` rewrite doesn't work for you

By default the browser talks only to the static site, and Render forwards `/api` requests to the backend. If your Render account can't proxy to the backend, point the frontend straight at the backend instead:

1. **spendwise → Environment:** add `VITE_API_URL=https://spendwise-api.onrender.com/api` (your backend URL followed by `/api`), then redeploy.
2. **spendwise-api → Environment:** add
   - `CORS_ORIGINS=https://spendwise.onrender.com` (your static site URL)
   - `COOKIE_SAMESITE=none`

The catch: the two `onrender.com` addresses count as different sites, so the refresh cookie becomes a third-party cookie. Browsers that block those, such as Safari, will sign you out when you reload the page. The rewrite setup avoids this, which is why it's the default.

---

## Putting it on your resume

- Add the live URL and the GitHub link to the top of `README.md`, and pin the repository on your GitHub profile.
- Point to the green CI badge. It shows the project is tested automatically: backend unit and API tests, frontend tests, a Docker build, and Playwright browser tests.

## Sources

- Render free plan limits: <https://render.com/docs/free>
- Render Blueprint (`render.yaml`) reference: <https://render.com/docs/blueprint-spec>
- Render static-site redirects and rewrites: <https://render.com/docs/redirects-rewrites>
- Neon free plan: <https://neon.com/pricing> and <https://neon.com/faqs/free-plan-limits-and-quotas>
- Gemini API pricing, free tier and models: <https://ai.google.dev/gemini-api/docs/pricing>, <https://ai.google.dev/gemini-api/docs/models>
