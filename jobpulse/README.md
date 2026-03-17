# JobPulse (Flask + Postgres)

This app used to store users/tracker/jobs in local SQLite files. It now supports a **shared Postgres database** so you can log in from any device.

## Required environment variables

- `DATABASE_URL`: Postgres connection string (example: `postgresql://USER:PASSWORD@HOST:5432/DBNAME`)
- `SECRET_KEY`: a long random string used to sign session cookies

Optional (for local/dev):

- `PORT`: defaults to `5000`
- `FLASK_DEBUG`: set to `1` for debug

Optional (Adzuna scraper):

- `ADZUNA_APP_ID`
- `ADZUNA_APP_KEY`

## Local run

```bash
pip install -r requirements.txt
set DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DBNAME
set SECRET_KEY=change-me
python app.py
```

## Load jobs into Postgres

1) Scrape:

```bash
python scraper.py
```

2) Process + write to DB (requires `DATABASE_URL`):

```bash
python processor.py
```

## Deploy (Render-style)

This repo includes:

- `Procfile`: `web: gunicorn wsgi:app`
- `wsgi.py`: exports the Flask `app`

On your host, set `DATABASE_URL` and `SECRET_KEY` in the service environment variables.

