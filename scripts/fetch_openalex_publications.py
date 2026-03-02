"""
Fetch additional COST CA19130 publications from OpenAlex.org API.

Strategy:
1. Search for works acknowledging "CA19130" in fulltext/grants
2. Search for works by key Action members (2020-2024) in relevant topics
3. Deduplicate against existing 100 publications
4. Output new publications in the same Markdown format as Section 05
"""

import json
import re
import sys
import time
import urllib.request
import urllib.parse
import urllib.error
from pathlib import Path

OPENALEX_BASE = "https://api.openalex.org"
MAILTO = "josterri@googlemail.com"  # polite pool
REPO_ROOT = Path(__file__).parent.parent
EXISTING_PUBS_FILE = REPO_ROOT / "report" / "sections" / "05-publications.md"
OUTPUT_JSON = REPO_ROOT / "input" / "openalex" / "openalex_new_publications.json"
OUTPUT_MD = REPO_ROOT / "input" / "openalex" / "openalex_new_publications.md"

# Key authors from COST CA19130 leadership + prolific contributors
# Format: display name for matching, OpenAlex author ID if known
KEY_AUTHORS = {
    "Jörg Osterrieder": None,
    "Joerg Osterrieder": None,
    "Wolfgang Karl Härdle": None,
    "Wolfgang Karl Hardle": None,
    "Petre Lameski": None,
    "Peter Schwendner": None,
    "Valerio Poti": None,
    "Roman Matkovskyy": None,
    "Florentina Paraschiv": None,
    "Branka Hadji Misheva": None,
    "Codruta Mare": None,
    "Marcos Lopez de Prado": None,
    "Bruno Spilak": None,
    "Danial Saef": None,
    "Alessandra Tanda": None,
    "Ronald Hochreiter": None,
    "Ioana Coita": None,
    "Catarina Silva": None,
    "Georgios Sermpinis": None,
    "Souhir Ben Amor": None,
}


def api_get(url, params=None):
    """Make a GET request to OpenAlex API with polite pool."""
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url)
    req.add_header("User-Agent", f"COST-CA19130-Report/1.0 (mailto:{MAILTO})")
    req.add_header("Accept", "application/json")

    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = 2 ** (attempt + 1)
                print(f"  Rate limited, waiting {wait}s...")
                time.sleep(wait)
                continue
            raise
        except Exception as e:
            if attempt < 2:
                time.sleep(2)
                continue
            raise
    return None


def extract_existing_dois():
    """Extract DOIs already in Section 05."""
    dois = set()
    text = EXISTING_PUBS_FILE.read_text(encoding="utf-8")
    for match in re.finditer(r'\*\*DOI:\*\* \[([^\]]+)\]', text):
        doi = match.group(1).strip().lower()
        dois.add(doi)
    print(f"Found {len(dois)} existing DOIs in Section 05")
    return dois


def resolve_author_ids():
    """Look up OpenAlex author IDs for key authors."""
    author_ids = {}
    for name in KEY_AUTHORS:
        params = {
            "search": name,
            "per_page": 3,
            "mailto": MAILTO,
        }
        try:
            data = api_get(f"{OPENALEX_BASE}/authors", params)
            if data and data.get("results"):
                for result in data["results"]:
                    display = result.get("display_name", "")
                    # Fuzzy match: compare lowercased, ignore accents
                    if (name.lower().replace("ö", "o").replace("ä", "a")
                            in display.lower().replace("ö", "o").replace("ä", "a")
                            or display.lower().replace("ö", "o").replace("ä", "a")
                            in name.lower().replace("ö", "o").replace("ä", "a")):
                        aid = result["id"].split("/")[-1]
                        works_count = result.get("works_count", 0)
                        author_ids[name] = {
                            "id": aid,
                            "display_name": display,
                            "works_count": works_count,
                        }
                        print(f"  {name} -> {aid} ({display}, {works_count} works)")
                        break
                else:
                    # Take first result if no exact match
                    result = data["results"][0]
                    aid = result["id"].split("/")[-1]
                    author_ids[name] = {
                        "id": aid,
                        "display_name": result.get("display_name", ""),
                        "works_count": result.get("works_count", 0),
                    }
                    print(f"  {name} -> {aid} ({result.get('display_name', '')} [approx])")
        except Exception as e:
            print(f"  {name} -> ERROR: {e}")
        time.sleep(0.15)  # Be polite
    return author_ids


def search_by_grant_acknowledgment(existing_dois):
    """Search for works acknowledging CA19130."""
    print("\n--- Searching for works acknowledging 'CA19130' ---")
    works = {}

    # Strategy 1: Search fulltext for CA19130
    for query in ["CA19130", "COST Action CA19130", "COST CA19130"]:
        params = {
            "search": query,
            "filter": "publication_year:2020-2025",
            "per_page": 200,
            "mailto": MAILTO,
        }
        try:
            data = api_get(f"{OPENALEX_BASE}/works", params)
            if data and data.get("results"):
                count = len(data["results"])
                print(f"  Query '{query}': {data.get('meta', {}).get('count', '?')} total, {count} returned")
                for w in data["results"]:
                    doi = (w.get("doi") or "").replace("https://doi.org/", "").lower()
                    if doi and doi not in existing_dois and doi not in works:
                        works[doi] = w
            time.sleep(0.2)
        except Exception as e:
            print(f"  Query '{query}': ERROR - {e}")

    # Strategy 2: Search by funder/grant ID
    for funder_query in ["CA19130"]:
        params = {
            "filter": f"grants.funder_display_name:COST,publication_year:2020-2025",
            "search": funder_query,
            "per_page": 200,
            "mailto": MAILTO,
        }
        try:
            data = api_get(f"{OPENALEX_BASE}/works", params)
            if data and data.get("results"):
                count = len(data["results"])
                print(f"  Funder search '{funder_query}': {data.get('meta', {}).get('count', '?')} total, {count} returned")
                for w in data["results"]:
                    doi = (w.get("doi") or "").replace("https://doi.org/", "").lower()
                    if doi and doi not in existing_dois and doi not in works:
                        works[doi] = w
            time.sleep(0.2)
        except Exception as e:
            print(f"  Funder search: ERROR - {e}")

    print(f"  Found {len(works)} new works from grant/acknowledgment search")
    return works


def search_by_authors(author_ids, existing_dois, already_found):
    """Search for works by key authors in fintech/AI/finance topics (2020-2024)."""
    print("\n--- Searching for works by key authors ---")
    works = {}
    combined_exclude = existing_dois | set(already_found.keys())

    # Pick the most prolific authors to search
    top_authors = sorted(
        author_ids.items(),
        key=lambda x: x[1].get("works_count", 0),
        reverse=True,
    )[:15]

    for name, info in top_authors:
        aid = info["id"]
        params = {
            "filter": f"authorships.author.id:{aid},publication_year:2020-2025",
            "per_page": 200,
            "sort": "cited_by_count:desc",
            "mailto": MAILTO,
        }
        try:
            data = api_get(f"{OPENALEX_BASE}/works", params)
            if data and data.get("results"):
                total = data.get("meta", {}).get("count", "?")
                new_count = 0
                for w in data["results"]:
                    doi = (w.get("doi") or "").replace("https://doi.org/", "").lower()
                    if doi and doi not in combined_exclude and doi not in works:
                        # Filter: must be related to finance/AI/fintech
                        title = (w.get("title") or "").lower()
                        concepts = [c.get("display_name", "").lower()
                                    for c in (w.get("concepts") or [])]
                        topics = [t.get("display_name", "").lower()
                                  for t in (w.get("topics") or [])]
                        all_text = title + " " + " ".join(concepts) + " " + " ".join(topics)

                        finance_kw = ["financ", "fintech", "banking", "credit",
                                      "blockchain", "crypto", "risk", "portfolio",
                                      "trading", "market", "econom", "monetary",
                                      "investment", "asset", "stock", "volatil",
                                      "fraud", "insurance", "payment", "digital currenc",
                                      "defi", "smart contract", "token"]
                        ai_kw = ["machine learning", "deep learning", "neural network",
                                 "artificial intelligence", "explainabl", "interpret",
                                 "natural language", "nlp", "transformer", "bert",
                                 "random forest", "gradient boost", "xgboost",
                                 "classification", "prediction", "forecast",
                                 "clustering", "reinforcement learning"]

                        has_finance = any(kw in all_text for kw in finance_kw)
                        has_ai = any(kw in all_text for kw in ai_kw)

                        # Include if finance+AI, or if strongly finance-related
                        if has_finance and has_ai:
                            works[doi] = w
                            new_count += 1
                        elif has_finance and w.get("cited_by_count", 0) >= 5:
                            works[doi] = w
                            new_count += 1

                print(f"  {name}: {total} total works, {new_count} new finance/AI matches")
            time.sleep(0.2)
        except Exception as e:
            print(f"  {name}: ERROR - {e}")

    print(f"  Found {len(works)} new works from author search")
    return works


def format_work_to_markdown(work, pub_number):
    """Format an OpenAlex work record to Markdown matching Section 05 format."""
    title = work.get("title") or "Untitled"
    doi = (work.get("doi") or "").replace("https://doi.org/", "")

    # Authors
    authorships = work.get("authorships") or []
    author_names = []
    countries = set()
    for a in authorships:
        aname = a.get("author", {}).get("display_name", "")
        if aname:
            author_names.append(aname)
        for inst in (a.get("institutions") or []):
            cc = inst.get("country_code")
            if cc:
                countries.add(cc)

    if len(author_names) > 5:
        authors_str = "; ".join(author_names[:5]) + "; et al."
    else:
        authors_str = "; ".join(author_names)

    # Type
    work_type = work.get("type", "article")
    type_map = {
        "journal-article": "Journal article",
        "article": "Journal article",
        "book-chapter": "Book chapter",
        "book": "Book",
        "proceedings-article": "Conference paper",
        "posted-content": "Preprint",
        "preprint": "Preprint",
        "dataset": "Dataset",
        "report": "Report",
    }
    pub_type = type_map.get(work_type, work_type.replace("-", " ").title())

    # Source/journal
    source = work.get("primary_location", {}) or {}
    source_obj = source.get("source") or {}
    journal = source_obj.get("display_name", "")
    publisher = source_obj.get("host_organization_name", "")

    # Volume/issue/pages
    biblio = work.get("biblio") or {}
    vol = biblio.get("volume", "")
    issue = biblio.get("issue", "")
    first_page = biblio.get("first_page", "")
    last_page = biblio.get("last_page", "")
    pub_details = journal
    if vol:
        pub_details += f", Volume {vol}"
    if issue:
        pub_details += f", Issue {issue}"
    if first_page and last_page:
        pub_details += f", pp. {first_page}--{last_page}"

    # Open access
    oa = work.get("open_access", {}) or {}
    is_oa = "Y" if oa.get("is_oa") else "N"

    # Countries
    countries_str = ", ".join(sorted(countries)) if countries else "Other"

    # Year
    year = work.get("publication_year", "")

    # Citation count
    cited = work.get("cited_by_count", 0)

    lines = [
        f"### Publication {pub_number}",
        f"- **Title:** {title}",
        f"- **Authors:** {authors_str}",
    ]
    if doi:
        lines.append(f"- **DOI:** [{doi}](https://doi.org/{doi})")
    lines.append(f"- **Type:** {pub_type}")
    if pub_details:
        lines.append(f"- **Published in:** {pub_details}")
    if publisher:
        lines.append(f"- **Published by:** {publisher}")
    if year:
        lines.append(f"- **Year:** {year}")
    lines.append(f"- **Countries:** {countries_str}")
    lines.append(f"- **Open Access:** {is_oa}")
    lines.append(f"- **Citations:** {cited}")
    lines.append(f"- **Source:** OpenAlex")
    lines.append(f"- **Peer Reviewed:** {'Y' if pub_type == 'Journal article' else '--'}")
    lines.append("")
    return "\n".join(lines)


def main():
    print("=" * 60)
    print("OpenAlex Publication Fetcher for COST CA19130")
    print("=" * 60)

    # Step 1: Extract existing DOIs
    existing_dois = extract_existing_dois()

    # Step 2: Resolve author IDs
    print("\n--- Resolving author IDs ---")
    author_ids = resolve_author_ids()
    print(f"Resolved {len(author_ids)} author IDs")

    # Step 3: Search by grant acknowledgment (CA19130)
    grant_works = search_by_grant_acknowledgment(existing_dois)

    # Step 4: Search by key authors
    author_works = search_by_authors(author_ids, existing_dois, grant_works)

    # Step 5: Merge and deduplicate
    all_new = {}
    all_new.update(grant_works)
    all_new.update(author_works)

    # Sort by citation count (descending)
    sorted_works = sorted(
        all_new.values(),
        key=lambda w: w.get("cited_by_count", 0),
        reverse=True,
    )

    print(f"\n{'=' * 60}")
    print(f"TOTAL NEW PUBLICATIONS FOUND: {len(sorted_works)}")
    print(f"  From grant/acknowledgment search: {len(grant_works)}")
    print(f"  From author search: {len(author_works)}")
    print(f"  (after dedup and excluding existing {len(existing_dois)})")
    print(f"{'=' * 60}")

    # Step 6: Save JSON
    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    json_output = []
    for w in sorted_works:
        json_output.append({
            "doi": (w.get("doi") or "").replace("https://doi.org/", ""),
            "title": w.get("title", ""),
            "year": w.get("publication_year"),
            "cited_by_count": w.get("cited_by_count", 0),
            "type": w.get("type", ""),
            "source": ((w.get("primary_location") or {}).get("source") or {}).get("display_name", ""),
            "authors": [a.get("author", {}).get("display_name", "")
                        for a in (w.get("authorships") or [])[:10]],
            "is_oa": (w.get("open_access", {}) or {}).get("is_oa", False),
            "openalex_id": w.get("id", ""),
        })

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(json_output, f, indent=2, ensure_ascii=False)
    print(f"\nSaved JSON to {OUTPUT_JSON}")

    # Step 7: Save Markdown
    md_lines = [
        "# Additional Publications from OpenAlex",
        "",
        f"*{len(sorted_works)} additional publications found via OpenAlex.org API, "
        f"not present in the original e-COST list of 100 publications.*",
        "",
        "---",
        "",
    ]

    for i, w in enumerate(sorted_works, start=101):
        md_lines.append(format_work_to_markdown(w, i))

    with open(OUTPUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))
    print(f"Saved Markdown to {OUTPUT_MD}")

    # Print top 20 by citations
    print(f"\n--- Top 20 by citation count ---")
    for i, w in enumerate(sorted_works[:20], 1):
        doi = (w.get("doi") or "").replace("https://doi.org/", "")
        title = (w.get("title") or "")[:70]
        # Sanitize for Windows console
        title = title.encode("ascii", "replace").decode("ascii")
        cited = w.get("cited_by_count", 0)
        year = w.get("publication_year", "?")
        print(f"  {i:3d}. [{cited:5d} cites] ({year}) {title}...")

    return len(sorted_works)


if __name__ == "__main__":
    count = main()
    sys.exit(0)
