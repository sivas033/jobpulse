"""
processor.py - Cleans and processes raw job data from multiple sources.
"""

import json
import pandas as pd
import os
from sqlalchemy import create_engine

def load_raw_data(filename="data/raw_jobs.json"):
    if not os.path.exists(filename):
        print(f"❌ File not found: {filename}. Run scraper.py first!")
        return []
    with open(filename, "r") as f:
        return json.load(f)

def clean_jobs(jobs):
    df = pd.DataFrame(jobs)
    print(f"📊 Raw records: {len(df)}")

    df.drop_duplicates(subset=["id"], inplace=True)
    df["location"]  = df["location"].fillna("Remote").replace("", "Remote")
    df["company"]   = df["company"].fillna("Unknown").str.strip()
    df["title"]     = df["title"].fillna("Unknown Role").str.strip()
    df["tags"]      = df["tags"].fillna("")
    df["source"]    = df["source"].fillna("Unknown")

    df["salary_min"] = pd.to_numeric(df["salary_min"], errors="coerce")
    df["salary_max"] = pd.to_numeric(df["salary_max"], errors="coerce")
    df["salary_avg"] = df[["salary_min", "salary_max"]].mean(axis=1)

    def get_job_level(title):
        t = str(title).lower()
        if any(w in t for w in ["senior","sr.","lead","principal","staff","head"]):
            return "Senior"
        elif any(w in t for w in ["junior","jr.","entry","intern","trainee","graduate"]):
            return "Junior"
        elif any(w in t for w in ["manager","director","vp","chief","president","cto","ceo"]):
            return "Management"
        return "Mid-Level"

    def get_category(row):
        t = str(row.get("title","")).lower()
        tags = str(row.get("tags","")).lower()
        combined = t + " " + tags

        if any(w in combined for w in ["machine-learning","deep-learning","ai","nlp","data scientist","data science"]):
            return "AI/ML"
        elif any(w in combined for w in ["data engineer","data analyst","analytics","spark","sql","pandas","bi "]):
            return "Data"
        elif any(w in combined for w in ["frontend","react","vue","angular","css","html","ui "]):
            return "Frontend"
        elif any(w in combined for w in ["backend","django","flask","fastapi","rails","php","java","golang","rust","node"]):
            return "Backend"
        elif any(w in combined for w in ["devops","aws","cloud","azure","gcp","docker","kubernetes","terraform","sre"]):
            return "DevOps/Cloud"
        elif any(w in combined for w in ["marketing","seo","content","growth","social media","brand","email"]):
            return "Marketing"
        elif any(w in combined for w in ["sales","account","business development","revenue","crm"]):
            return "Sales"
        elif any(w in combined for w in ["design","ux","ui","figma","product design","graphic"]):
            return "Design"
        elif any(w in combined for w in ["support","customer","helpdesk","service","success"]):
            return "Customer Support"
        elif any(w in combined for w in ["finance","accounting","payroll","tax","audit","bookkeep"]):
            return "Finance"
        elif any(w in combined for w in ["hr","human resource","recruit","talent","people ops"]):
            return "HR"
        elif any(w in combined for w in ["writing","copywrite","editor","content writer","journalist"]):
            return "Writing"
        elif any(w in combined for w in ["product manager","product owner","scrum","agile","pm "]):
            return "Product"
        elif any(w in combined for w in ["legal","lawyer","attorney","compliance","counsel"]):
            return "Legal"
        else:
            return "Other"

    df["job_level"] = df["title"].apply(get_job_level)
    df["category"]  = df.apply(get_category, axis=1)
    df["date_posted"] = pd.to_datetime(df["date_posted"], errors="coerce")
    df["year_month"]  = df["date_posted"].dt.to_period("M").astype(str)
    df.drop(columns=["description"], inplace=True, errors="ignore")

    print(f"✅ Clean records: {len(df)}")
    print(f"\nCategories:\n{df['category'].value_counts().to_string()}")
    print(f"\nSources:\n{df['source'].value_counts().to_string()}")
    return df

def _normalize_db_url(db_url: str) -> str:
    if db_url.startswith("postgres://"):
        return "postgresql://" + db_url[len("postgres://"):]
    return db_url

def save_to_database(df, table_name="jobs"):
    """
    Writes the cleaned jobs dataframe to the shared database.
    Requires DATABASE_URL env var (Postgres in production).
    """
    db_url = os.environ.get("DATABASE_URL")
    if not db_url:
        raise RuntimeError("DATABASE_URL is not set. Set it to your Postgres connection string.")

    engine = create_engine(_normalize_db_url(db_url), pool_pre_ping=True)
    # Replace whole table (simple + consistent with old behavior)
    df.to_sql(table_name, engine, if_exists="replace", index=False, method="multi", chunksize=2000)
    print(f"\n💾 Saved to database table '{table_name}' ({len(df)} rows)")

def save_to_csv(df, filename="data/clean_jobs.csv"):
    df.to_csv(filename, index=False)
    print(f"💾 CSV: {filename}")

if __name__ == "__main__":
    print("=== Job Market Data Processor ===\n")
    raw = load_raw_data()
    if raw:
        df = clean_jobs(raw)
        save_to_database(df)
        save_to_csv(df)
        print("\n✅ Done! Run: streamlit run dashboard.py")