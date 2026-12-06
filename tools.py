import requests
import re
import html
from pypdf import PdfReader
from concurrent.futures import ThreadPoolExecutor

GREENHOUSE = {
    "Arcesium": "arcesiumllc",
    "Truveta": "truveta",
    "Redwood Software": "redwoodsoftware",
    "DoorDash India": "doordashindia",
    "Addepar": "addepar1",
    "Speechify": "speechify",
    "Point72": "point72"
}

LEVER = {
    "Meesho": "meesho",
    "Paytm Payments": "paytmpayments",
    "CRED": "cred",
    "PDI Technologies": "pditechnologies",
    "Keyloop": "keyloop"
}

ASHBY = {
    "Gainsight": "gainsight",
    "Ema": "ema",
    "Sycamore": "sycamore",
    "Avoca": "avoca"
}

# Read PDF resume
def read_resume(file):
    reader = PdfReader(file)

    return "\n".join(
        page.extract_text() or ""
        for page in reader.pages
    )


# Remove HTML tags
def clean(text):
    text = html.unescape(text or "")
    return re.sub(r"<[^>]+>", " ", text).strip()


# Common format for all APIs
def make_job(company, title, location,
             description, url, source):

    return {
        "company": company,
        "title": title,
        "location": location,
        "description": clean(description),
        "url": url,
        "source": source
    }


# Common API request
def get_json(url, params=None):

    response = requests.get(
        url, params=params, timeout=10
    )

    response.raise_for_status()
    return response.json()


# Greenhouse API
def greenhouse_jobs():

    results = []

    for company, token in GREENHOUSE.items():

        try:
            data = get_json(
                f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs",
                {"content": "true"}
            )

            for j in data.get("jobs", []):

                results.append(make_job(
                    company,
                    j["title"],
                    j["location"]["name"],
                    j.get("content", ""),
                    j["absolute_url"],
                    "Greenhouse"
                ))

        except Exception as e:
            print(f"Greenhouse - {company}: {e}")

    return results


# Lever API
def lever_jobs():

    results = []

    for company, token in LEVER.items():

        try:
            data = get_json(
                f"https://api.lever.co/v0/postings/{token}",
                {"mode": "json"}
            )

            for j in data:

                categories = j.get("categories", {})

                locations = categories.get(
                    "allLocations"
                ) or [categories.get("location", "")]

                place = ", ".join(locations)

                description = j.get("descriptionPlain", "")

                for item in j.get("lists", []):
                    description += "\n" + clean(
                        item.get("content", "")
                    )

                results.append(make_job(
                    company,
                    j["text"],
                    place,
                    description,
                    j["hostedUrl"],
                    "Lever"
                ))

        except Exception as e:
            print(f"Lever - {company}: {e}")

    return results


# Ashby API
def ashby_jobs():

    results = []

    for company, token in ASHBY.items():

        try:
            data = get_json(
                f"https://api.ashbyhq.com/posting-api/job-board/{token}"
            )

            for j in data.get("jobs", []):

                if j.get("isListed") is False:
                    continue

                results.append(make_job(
                    company,
                    j["title"],
                    j.get("location", ""),
                    j.get("descriptionPlain", ""),
                    j["jobUrl"],
                    "Ashby"
                ))

        except Exception as e:
            print(f"Ashby - {company}: {e}")

    return results


# JobsForce India API
def jobsforce_jobs(role, location):

    results = []

    base = "https://jobsforceindia.com/api/public/v1/jobs"

    params = {
        "q": role,
        "per_page": 10
    }

    if location.lower() == "remote":
        params["work_mode"] = "remote"

    elif location and location.lower() != "india":
        params["city"] = location

    try:
        data = get_json(base, params)

        for note in data.get("notes", []):
            print("JobsForce:", note)

        for j in data.get("results", []):

            # Retrieve full job description
            try:
                detail = get_json(f"{base}/{j['id']}")
                j.update(detail)

            except requests.RequestException:
                continue

            hiring = j.get("hiring", {})
            loc = j.get("location", {})

            if hiring.get("type") == "agency":
                company = "Confidential employer (JobsForce)"
            else:
                company = hiring.get("display", "Unknown")

            place = ", ".join(
                str(v) for v in [
                    loc.get("city"),
                    loc.get("state"),
                    loc.get("country")
                ] if v
            )

            if loc.get("remote"):
                place += " Remote"

            description = j.get("description", "")

            for field in [
                "responsibilities",
                "qualifications",
                "skills"
            ]:
                description += "\n" + "\n".join(
                    j.get(field, [])
                )

            results.append(make_job(
                company,
                j["title"],
                place,
                description,
                j["url"],
                "JobsForce India"
            ))

    except Exception as e:
        print(f"JobsForce India: {e}")

    return results


# Indian location filtering
def location_matches(location, place):

    location = location.lower().strip()
    place = place.lower()

    if not location:
        return True

    if location == "india":

        cities = [
            "india", "hyderabad", "bangalore",
            "bengaluru", "mumbai", "delhi",
            "pune", "chennai", "noida",
            "gurgaon", "gurugram", "kolkata",
            "ahmedabad", "kochi", "bhubaneswar",
            "telangana", "karnataka"
        ]

        return any(city in place for city in cities)

    if location in ["bangalore", "bengaluru"]:
        return "bangalore" in place or "bengaluru" in place

    return location in place


# Main combined search function
def search_jobs(role, location):

    # Search all four sources concurrently
    with ThreadPoolExecutor(max_workers=4) as pool:

        tasks = [
            pool.submit(greenhouse_jobs),
            pool.submit(lever_jobs),
            pool.submit(ashby_jobs),
            pool.submit(jobsforce_jobs, role, location)
        ]

        all_jobs = []

        for task in tasks:
            all_jobs.extend(task.result())

    filtered = []
    seen = set()

    for job in all_jobs:

        title = job["title"].lower()

        role_match = all(
            word in title
            for word in role.lower().split()
        )

        place_match = location_matches(
            location, job["location"]
        )

        # Remove duplicate job URLs
        url = job["url"]

        if role_match and place_match and url not in seen:

            filtered.append(job)
            seen.add(url)

    print("Total matching jobs:", len(filtered))

    return filtered[:60]