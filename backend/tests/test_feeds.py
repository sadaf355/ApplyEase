import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.feeds import html_to_text, map_arbeitnow  # noqa: E402

ITEM = {
    "slug": "Junior Data Analyst-berlin-123",
    "title": "Junior Data Analyst",
    "company_name": "Example GmbH",
    "description": "<p>Build <b>dashboards</b> with SQL.</p><ul><li>Weekly reports</li><li>Data cleaning</li></ul>"
    "<script>alert(1)</script><p>Apply before 30 June 2027.</p>",
    "remote": True,
    "location": "Berlin",
    "job_types": ["Full Time"],
    "tags": ["SQL", "Excel"],
    "url": "https://www.arbeitnow.com/jobs/companies/example/junior-data-analyst-123",
}


def test_html_to_text_keeps_structure_and_drops_scripts():
    text = html_to_text(ITEM["description"])
    assert "alert(1)" not in text and "<" not in text
    assert "- Weekly reports" in text and "- Data cleaning" in text
    assert text.splitlines()[0] == "Build dashboards with SQL."


def test_maps_a_listing_onto_job_fields():
    job = map_arbeitnow(ITEM)
    assert job["id"].startswith("feed-arbeitnow-") and " " not in job["id"]
    assert job["location"] == "Berlin · Remote" and job["type"] == "Full Time"
    assert job["skills"] == ["SQL", "Excel"]
    assert job["apply_url"].startswith("https://www.arbeitnow.com/")
    assert job["original_text"].startswith("Junior Data Analyst — Example GmbH")


def test_rejects_unusable_listings():
    assert map_arbeitnow({**ITEM, "url": "javascript:alert(1)"}) is None
    assert map_arbeitnow({**ITEM, "url": ""}) is None
    assert map_arbeitnow({**ITEM, "title": ""}) is None
    assert map_arbeitnow({**ITEM, "description": "<p>too short</p>"}) is None
    assert map_arbeitnow({k: v for k, v in ITEM.items() if k != "slug"}) is None


def test_remote_only_and_missing_location():
    job = map_arbeitnow({**ITEM, "location": "", "job_types": []})
    assert job["location"] == "Remote" and job["type"] == "Not stated"
