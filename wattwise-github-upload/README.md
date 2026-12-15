# ⚡ WattWise — Home Electricity Usage Tracker

WattWise is a full-stack SaaS home electricity monitoring dashboard built with **Python, Flask, PostgreSQL, HTML5, CSS3, JavaScript, and Chart.js**. It enables households to profile appliances, record daily runtime, calculate accurate kilowatt-hour (kWh) consumption, configure utility tariffs, forecast monthly bills, and export audit-ready reports.

---

## ✨ Key Features

- **Premium Dark SaaS UI**: Dark navy aesthetic with electric blue, cyan, and emerald accents, glassmorphism cards, animated SVG grid telemetry, and responsive sidebar/mobile drawer navigation.
- **Interactive Landing Page (`/`)**: Animated live load waveform, feature showcase, interactive real-time bill estimator sliders, and 1-click Live Demo launcher.
- **Secure Authentication**: Registration, login, logout, Werkzeug password hashing (`scrypt`/`pbkdf2`), HttpOnly sessions, CSRF token validation on all mutations, and strict per-user PostgreSQL isolation.
- **Real-Time Energy Dashboard (`/dashboard`)**:
  - Monthly kWh consumption with month-over-month delta
  - Estimated monthly electricity bill (Energy Charge + Fixed Monthly Charge + Utility Tax)
  - Connected appliances & rated kW load, daily average kWh, peak day, and monthly budget progress bar
  - Interactive **Chart.js** visualizations: Daily Consumption Line Chart (toggle kWh vs. Cost), 6-Month Comparison Bar Chart, and Appliance-wise Doughnut / Ranked Bar Chart
- **Complete Appliance Management (`/appliances`)**: Add, edit, pause/activate, search, filter by category, and delete appliances with wattage, quantity, standby draw, and daily default hours.
- **Usage Records & Live Calculator (`/usage`)**: Single-entry usage logger with live `kWh = (Watts × Hours × Qty) / 1000` preview, **Batch Log Day** modal for logging multiple active appliances at once, date/appliance filters, edit/delete, and CSV export.
- **Monthly Reports (`/reports`)**: Detailed itemized utility bill breakdown, kWh & cost budget gauges, category doughnut chart, daily profile chart, CO₂ footprint estimate, printable view, and CSV download.
- **Profile & Tariff Settings (`/profile`, `/settings`)**: Update profile, currency, timezone, password, monthly budget targets, and manage multiple electricity tariff plans.

---

## 🗂 Project Structure

```text
wattwise/
├── .env.example              # Environment variable template
├── .gitignore
├── Procfile                  # Gunicorn process command for cloud deployment
├── README.md
├── requirements.txt
├── run.py                    # Local development runner
├── wsgi.py                   # Production WSGI entry point
├── .vscode/                  # VS Code debugger, settings, and extensions
├── database/
│   ├── schema.sql            # PostgreSQL schema (users, tariff, appliances, usage_records)
│   └── seed.py               # 6-month realistic demo data seeder
├── tests/
│   └── test_app.py           # End-to-end Flask + PostgreSQL integration tests
└── app/
    ├── __init__.py           # Application factory, CSRF/session hooks, error handlers
    ├── config.py
    ├── db.py                 # ThreadedConnectionPool & query helpers
    ├── utils/
    │   ├── calculations.py   # kWh & tariff bill calculations
    │   └── security.py       # @login_required, CSRF validation, input validators
    ├── routes/
    │   ├── main.py           # Landing page & /health
    │   ├── auth.py           # /register, /login, /demo-login, /logout
    │   ├── dashboard.py      # /dashboard & /api/dashboard/charts
    │   ├── appliances.py     # /appliances CRUD
    │   ├── usage.py          # /usage CRUD, batch log, CSV export
    │   ├── reports.py        # /reports monthly breakdown & CSV export
    │   ├── profile.py        # /profile & password change
    │   └── settings.py       # /settings tariffs & monthly budgets
    ├── static/
    │   ├── css/styles.css
    │   ├── img/favicon.svg
    │   ├── js/               # app.js, landing.js, dashboard.js, appliances.js, usage.js, reports.js
    │   └── vendor/chart.umd.min.js
    └── templates/            # Jinja2 templates & error pages (400, 403, 404, 500)
```

---

## 🗄 PostgreSQL Database Schema

`database/schema.sql` creates four relational tables with foreign keys (`ON DELETE CASCADE`), `CHECK` constraints, indexes, and `updated_at` triggers:

1. **`users`**: Account credentials, currency, monthly kWh/amount budgets, timezone.
2. **`tariff`**: User-specific electricity tariff plans (`rate_per_kwh`, `fixed_monthly_charge`, `tax_percent`, `is_active` with unique active-plan partial index).
3. **`appliances`**: Household devices (`wattage`, `quantity`, `default_hours_per_day`, `standby_watts`, `category`, `room`, `efficiency_rating`, `is_active`).
4. **`usage_records`**: Daily consumption logs (`usage_date`, `hours_used`, `quantity_used`, `wattage_snapshot`, `kwh_consumed`, `estimated_cost`, `notes`).

---

## 💻 Setup & Run Instructions (VS Code)

### 1. Open Project in VS Code
1. Open VS Code and select **File → Open Folder...** → choose this `wattwise` directory.
2. Install recommended extensions when prompted (Python, Debugpy, PostgreSQL Client).

### 2. Integrated PostgreSQL Database (Already Configured)
A dedicated PostgreSQL 18 cluster and `wattwise` database have already been initialized and integrated into this project:
- **Database**: `wattwise`
- **User / Password**: `wattwise` / `wattwise`
- **Host / Port**: `127.0.0.1:5433`
- **Config File**: `.env` (already created and wired)
- **Helper Scripts**: `./scripts/start_db.sh` and `./scripts/stop_db.sh` (plus `run.py` auto-starts the local cluster if stopped)

*(If setting up on a new machine, copy `.env.example` to `.env` and run `createdb -U postgres wattwise`.)*

### 4. Activate Virtual Environment & Install Dependencies
A `.venv` is already configured (or recreate it if moving machines):

```bash
python3 -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 5. Run the Application
- **Via VS Code Debugger**: Press **`F5`** and select **WattWise: Flask Dev Server** (or **WattWise: Run Script (run.py)**).
- **Via Terminal**:
  ```bash
  source .venv/bin/activate
  python run.py
  ```
- Open **http://127.0.0.1:5001** in your browser.
- On startup (`AUTO_INIT_DB=true`), WattWise automatically applies `database/schema.sql` and seeds the live demo account:
  - **Demo Email**: `alex@wattwise.io`
  - **Demo Password**: `WattWiseDemo123!`
  - *(Or click **Launch Live Demo** on the landing page / **1-Click Demo Login** on `/login`)*

---

## 🧪 Running Tests

```bash
source .venv/bin/activate
DATABASE_URL=postgresql://postgres:yourpassword@localhost:5432/wattwise python -m unittest tests/test_app.py -v
```

---

## 🚀 Deploying WattWise Online

### Option A: Render (Web Service + Managed PostgreSQL)
1. Push this repository to GitHub (`.env` and `.venv/` are excluded by `.gitignore`).
2. In **Render**, create a **PostgreSQL** database and copy its **Internal Database URL**.
3. Create a **Web Service** connected to your repo:
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 2 --threads 4` (already configured in `Procfile`)
4. Add Environment Variables on Render:
   - `DATABASE_URL` = *(Render PostgreSQL URL)*
   - `SECRET_KEY` = *(generate a strong random value)*
   - `FLASK_ENV` = `production`
   - `FLASK_DEBUG` = `0`
   - `SESSION_COOKIE_SECURE` = `true`
   - `AUTO_INIT_DB` = `true`
5. Deploy! Render will run `/health` and auto-initialize tables + demo data on first boot.

### Option B: Railway + Neon PostgreSQL
1. Provision a free serverless Postgres database on **Neon** (`neon.tech`) or **Railway**.
2. Deploy the Flask app on Railway using the included `Procfile` and set `DATABASE_URL`, `SECRET_KEY`, and `SESSION_COOKIE_SECURE=true`.
