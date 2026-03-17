"""
scraper.py - Multi-source Job Scraper with Parallel Fetching
Sources:
  1. RemoteOK API   - Tech jobs (free, no key)
  2. Arbeitnow API  - All job types worldwide (free, no key)
  3. Jobicy API     - Remote jobs all categories (free, no key)
  4. Adzuna API     - Millions of jobs worldwide, all industries (free API key)
Uses threading for fast parallel fetching.
"""

import requests
import json
import csv
import os
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

HEADERS = {"User-Agent": "JobMarketPipeline/2.0"}
OUTPUT_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'raw_jobs.json')
OUTPUT_CSV  = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'raw_jobs.csv')


# SOURCE 1: RemoteOK
REMOTEOK_TAGS = [
    "python", "javascript", "react", "nodejs", "java", "golang",
    "typescript", "aws", "devops", "data", "machine-learning", "ai",
    "frontend", "backend", "fullstack", "design", "marketing",
    "sales", "support", "finance", "legal", "hr", "writing",
    "manager", "engineer", "analyst", "developer"
]

def fetch_remoteok_tag(tag):
    url = f"https://remoteok.com/api?tag={tag}"
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        r.raise_for_status()
        data = r.json()
        jobs = data[1:] if isinstance(data, list) else []
        results = []
        for job in jobs:
            results.append({
                "id": f"rok_{job.get('id','')}",
                "source": "RemoteOK",
                "title": job.get("position", "N/A"),
                "company": job.get("company", "N/A"),
                "location": job.get("location", "Remote") or "Remote",
                "tags": ", ".join(job.get("tags", [])),
                "salary_min": job.get("salary_min"),
                "salary_max": job.get("salary_max"),
                "url": job.get("url", ""),
                "date_posted": job.get("date", ""),
                "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            })
        return results
    except Exception:
        return []

def fetch_remoteok_all():
    print("🌐 Source 1: RemoteOK...")
    all_jobs = []
    seen_ids = set()
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {executor.submit(fetch_remoteok_tag, tag): tag for tag in REMOTEOK_TAGS}
        for future in as_completed(futures):
            for job in future.result():
                if job["id"] not in seen_ids:
                    seen_ids.add(job["id"])
                    all_jobs.append(job)
    print(f"   ✅ RemoteOK: {len(all_jobs)} jobs")
    return all_jobs


# SOURCE 2: Arbeitnow — ALL job types
def fetch_arbeitnow():
    print("🌐 Source 2: Arbeitnow (all job categories)...")
    all_jobs = []
    seen_ids = set()

    def fetch_page(page):
        try:
            r = requests.get(f"https://www.arbeitnow.com/api/job-board-api?page={page}", headers=HEADERS, timeout=10)
            r.raise_for_status()
            return r.json().get("data", [])
        except Exception:
            return []

    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = {executor.submit(fetch_page, p): p for p in range(1, 11)}
        for future in as_completed(futures):
            for job in future.result():
                job_id = f"arb_{job.get('slug','')}"
                if job_id not in seen_ids:
                    seen_ids.add(job_id)
                    all_jobs.append({
                        "id": job_id,
                        "source": "Arbeitnow",
                        "title": job.get("title", "N/A"),
                        "company": job.get("company_name", "N/A"),
                        "location": job.get("location", "Remote") or "Remote",
                        "tags": ", ".join(job.get("tags", [])),
                        "salary_min": None,
                        "salary_max": None,
                        "url": job.get("url", ""),
                        "date_posted": str(job.get("created_at", "")),
                        "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    })
    print(f"   ✅ Arbeitnow: {len(all_jobs)} jobs")
    return all_jobs


# SOURCE 3: Jobicy — Remote all industries
def fetch_jobicy():
    print("🌐 Source 3: Jobicy (remote, all industries)...")
    all_jobs = []
    seen_ids = set()
    categories = ["engineering","design","marketing","sales","finance","hr","legal","support","writing","product","operations","education"]

    def fetch_cat(cat):
        try:
            r = requests.get(f"https://jobicy.com/api/v2/remote-jobs?count=50&category={cat}", headers=HEADERS, timeout=10)
            r.raise_for_status()
            return r.json().get("jobs", [])
        except Exception:
            return []

    def fetch_general():
        try:
            r = requests.get("https://jobicy.com/api/v2/remote-jobs?count=50", headers=HEADERS, timeout=10)
            r.raise_for_status()
            return r.json().get("jobs", [])
        except Exception:
            return []

    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(fetch_cat, c) for c in categories]
        futures.append(executor.submit(fetch_general))
        for future in as_completed(futures):
            for job in future.result():
                job_id = f"jcy_{job.get('id','')}"
                if job_id not in seen_ids:
                    seen_ids.add(job_id)
                    all_jobs.append({
                        "id": job_id,
                        "source": "Jobicy",
                        "title": job.get("jobTitle", "N/A"),
                        "company": job.get("companyName", "N/A"),
                        "location": job.get("jobGeo", "Remote") or "Remote",
                        "tags": ", ".join(job.get("jobIndustry", []) + job.get("jobType", [])),
                        "salary_min": job.get("annualSalaryMin"),
                        "salary_max": job.get("annualSalaryMax"),
                        "url": job.get("url", ""),
                        "date_posted": job.get("pubDate", ""),
                        "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    })
    print(f"   ✅ Jobicy: {len(all_jobs)} jobs")
    return all_jobs


# SOURCE 4: Adzuna — Millions of jobs worldwide, all industries
ADZUNA_APP_ID  = os.environ.get("ADZUNA_APP_ID", "")
ADZUNA_APP_KEY = os.environ.get("ADZUNA_APP_KEY", "")

# More pages for India specifically to get more Indian jobs
ADZUNA_CONFIG = {
    "in": {"pages": 5, "label": "India"},   # 5 pages = 250 jobs per category
    "us": {"pages": 3, "label": "USA"},
    "gb": {"pages": 3, "label": "UK"},
    "au": {"pages": 2, "label": "Australia"},
    "ca": {"pages": 2, "label": "Canada"},
    "sg": {"pages": 2, "label": "Singapore"},
    "za": {"pages": 2, "label": "South Africa"},
}

ADZUNA_CATEGORIES = [
    "it-jobs", "engineering-jobs", "scientific-jobs",
    "accounting-finance-jobs", "sales-jobs", "marketing-jobs",
    "hr-jobs", "healthcare-nursing-jobs", "teaching-jobs",
    "retail-jobs", "hospitality-catering-jobs", "legal-jobs",
    "creative-design-jobs", "customer-services-jobs", "logistics-warehouse-jobs",
    "admin-jobs", "trade-construction-jobs", "social-work-jobs"
]

def fetch_adzuna_page(country, category, page, country_label):
    """Fetch one page of Adzuna jobs for a country+category."""
    if not ADZUNA_APP_ID or not ADZUNA_APP_KEY:
        return []
    url = (
        f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"
        f"?app_id={ADZUNA_APP_ID}&app_key={ADZUNA_APP_KEY}"
        f"&results_per_page=50&category={category}&content-type=application/json"
    )
    try:
        r = requests.get(url, headers=HEADERS, timeout=12)
        r.raise_for_status()
        jobs = r.json().get("results", [])
        # Tag each job with country label so location filter works
        for job in jobs:
            existing_loc = job.get("location", {}).get("display_name", "")
            if country_label not in existing_loc:
                job["_country_label"] = country_label
            else:
                job["_country_label"] = ""
        return jobs
    except Exception:
        return []

def fetch_adzuna_all():
    """Fetch Adzuna jobs across countries and categories in parallel."""
    print("🌐 Source 4: Adzuna (worldwide, all industries)...")
    if not ADZUNA_APP_ID or not ADZUNA_APP_KEY:
        print("   ⚠️ Adzuna skipped (ADZUNA_APP_ID/ADZUNA_APP_KEY not set)")
        return []
    all_jobs = []
    seen_ids = set()

    # Build tasks — India gets more pages
    tasks = []
    for country, config in ADZUNA_CONFIG.items():
        for category in ADZUNA_CATEGORIES:
            for page in range(1, config["pages"] + 1):
                tasks.append((country, category, page, config["label"]))

    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(fetch_adzuna_page, c, cat, p, lbl): (c, cat, p, lbl) for c, cat, p, lbl in tasks}
        for future in as_completed(futures):
            for job in future.result():
                job_id = f"adz_{job.get('id','')}"
                if job_id not in seen_ids:
                    seen_ids.add(job_id)
                    cat_label = job.get("category", {}).get("label", "")
                    loc = job.get("location", {}).get("display_name", "")
                    country_label = job.get("_country_label", "")
                    # Append country name to location so filter works
                    full_location = f"{loc}, {country_label}".strip(", ") if country_label else loc or "Remote"
                    company = job.get("company", {}).get("display_name", "N/A")
                    all_jobs.append({
                        "id": job_id,
                        "source": "Adzuna",
                        "title": job.get("title", "N/A"),
                        "company": company,
                        "location": full_location,
                        "tags": cat_label,
                        "salary_min": job.get("salary_min"),
                        "salary_max": job.get("salary_max"),
                        "url": job.get("redirect_url", ""),
                        "date_posted": job.get("created", ""),
                        "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    })

    # Count by country for reporting
    india_count = sum(1 for j in all_jobs if "India" in j.get("location", ""))
    print(f"   ✅ Adzuna: {len(all_jobs)} jobs (India: {india_count})")
    return all_jobs


def fetch_all_jobs():
    print("=" * 50)
    print("🚀 Fetching jobs from 4 sources in parallel...")
    print("=" * 50)
    with ThreadPoolExecutor(max_workers=4) as executor:
        f1 = executor.submit(fetch_remoteok_all)
        f2 = executor.submit(fetch_arbeitnow)
        f3 = executor.submit(fetch_jobicy)
        f4 = executor.submit(fetch_adzuna_all)
        remoteok_jobs  = f1.result()
        arbeitnow_jobs = f2.result()
        jobicy_jobs    = f3.result()
        adzuna_jobs    = f4.result()

    all_jobs = remoteok_jobs + arbeitnow_jobs + jobicy_jobs + adzuna_jobs
    seen = set()
    unique_jobs = [j for j in all_jobs if j["id"] not in seen and not seen.add(j["id"])]
    print(f"\n✅ Total unique jobs: {len(unique_jobs)}")
    print(f"   RemoteOK: {len(remoteok_jobs)} | Arbeitnow: {len(arbeitnow_jobs)} | Jobicy: {len(jobicy_jobs)} | Adzuna: {len(adzuna_jobs)}")
    return unique_jobs


def save_raw_data(jobs):
    os.makedirs("data", exist_ok=True)
    with open(OUTPUT_JSON, "w") as f:
        json.dump(jobs, f, indent=2)
    print(f"💾 Saved to {OUTPUT_JSON}")

def save_to_csv(jobs):
    if not jobs:
        return
    os.makedirs("data", exist_ok=True)
    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=jobs[0].keys())
        writer.writeheader()
        writer.writerows(jobs)
    print(f"💾 CSV saved to {OUTPUT_CSV}")


if __name__ == "__main__":
    jobs = fetch_all_jobs()
    if jobs:
        save_raw_data(jobs)
        save_to_csv(jobs)
        print("\n✅ Done! Run processor.py next.")
    else:
        print("⚠️ No jobs fetched.")