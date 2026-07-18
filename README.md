# Gemstone Membership Website — GitHub + Supabase

A Flask website designed to be stored on GitHub and deployed to a Python host such as Render. Supabase provides PostgreSQL, user authentication, database tables, Row Level Security, and atomic purchase/redemption functions.

## Features

- Supabase email/password registration and login
- Home, Membership, and Profile pages
- Ten gemstone membership tiers
- Wallet balance and demo cash-in
- Server-side membership purchasing
- Server-side 24-hour redemption checks
- Paused reward cycle: a missed redemption does not accumulate extra claims
- Atomic PostgreSQL functions prevent duplicate balance updates
- Supabase Row Level Security policies
- GitHub-ready `.gitignore`, environment template, and Render Blueprint

## 1. Create the Supabase project

1. Create a project in Supabase.
2. Open **SQL Editor**.
3. Copy all contents of `supabase_schema.sql` and run it once.
4. In **Project Settings > API**, copy:
   - Project URL
   - anon/public key
   - service_role key
5. Never expose the service-role key in browser JavaScript or commit it to GitHub.

Supabase email confirmation may be enabled by default. For quick testing, either confirm the registration email or adjust the email provider settings in the Supabase Auth dashboard.

## 2. Run locally

```bash
python -m venv .venv
```

Activate the environment:

```bash
# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS/Linux
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create the environment file:

```bash
cp .env.example .env
```

On Windows, copy `.env.example` to `.env` manually. Add your actual Supabase values, then run:

```bash
python app.py
```

Open `http://127.0.0.1:5000`.

## 3. Upload to GitHub

Create an empty repository on GitHub, then run inside this project folder:

```bash
git init
git add .
git commit -m "Initial Supabase gemstone membership app"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git
git push -u origin main
```

The `.env` file is ignored and must never be committed.

## 4. Deploy from GitHub to Render

### Blueprint method

1. In Render, select **New > Blueprint**.
2. Connect the GitHub repository.
3. Render reads `render.yaml`.
4. Add the three requested Supabase environment values.
5. Deploy.

### Manual method

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Environment variables:
  - `SECRET_KEY`
  - `SUPABASE_URL`
  - `SUPABASE_ANON_KEY`
  - `SUPABASE_SERVICE_ROLE_KEY`
  - `COOKIE_SECURE=1`

## Project structure

```text
.
├── app.py
├── supabase_schema.sql
├── requirements.txt
├── render.yaml
├── Procfile
├── .env.example
├── .gitignore
├── static/
│   └── style.css
└── templates/
    ├── base.html
    ├── home.html
    ├── login.html
    ├── membership.html
    ├── profile.html
    └── register.html
```

## Security notes

- The service-role key is used only by the Flask server.
- Wallet, purchase, and redemption changes are executed in PostgreSQL functions.
- The browser countdown is visual only; PostgreSQL checks the actual server time.
- Demo cash-in does not charge real money.
- Replace demo cash-in with a verified payment webhook before launch.
- Add CSRF protection, rate limiting, audit tools, password reset, and an admin panel before production.
- Obtain legal advice before offering withdrawals, promised returns, referral earnings, or investment-like products.
