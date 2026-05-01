from __future__ import annotations

import requests
import os

CVAT_URL = os.getenv("CVAT_URL", "https://app.cvat.ai")
CVAT_USER = os.getenv("CVAT_USER", "sandrine.chateau@logiroad-center.com")
CVAT_PASSWORD = os.getenv("CVAT_PASSWORD", "Cvat2Combronde63!")


def get_auth_token(session: requests.Session) -> str:
    response = session.post(
        f"{CVAT_URL}/api/auth/login",
        json={"username": CVAT_USER, "password": CVAT_PASSWORD},
    )
    response.raise_for_status()
    return response.json()["key"]


def list_orgs(session: requests.Session) -> list[dict]:
    response = session.get(f"{CVAT_URL}/api/organizations")
    response.raise_for_status()
    return response.json().get("results", [])


def list_projects(session: requests.Session, org_slug: str) -> list[dict]:
    projects = []
    url = f"{CVAT_URL}/api/projects"

    while url:
        response = session.get(url, params={"page_size": 50, "org": org_slug})
        response.raise_for_status()
        data = response.json()
        projects.extend(data["results"])
        url = data.get("next")

    return projects


def main():
    with requests.Session() as session:
        token = get_auth_token(session)
        session.headers.update({"Authorization": f"Token {token}"})

        orgs = list_orgs(session)
        if not orgs:
            print("Aucune organisation trouvée pour ce compte.")
            return

        for org in orgs:
            slug = org["slug"]
            print(f"\nOrganisation : {org['name']} (slug: {slug})")
            print("-" * 40)

            projects = list_projects(session, slug)
            if not projects:
                print("  Aucun projet.")
                continue

            print(f"  {len(projects)} projet(s):\n")
            for p in projects:
                print(f"  [{p['id']:4d}] {p['name']}")
                if p.get("labels"):
                    labels = p["labels"]
                    label_names = [l["name"] if isinstance(l, dict) else l for l in labels]
                    print(f"         labels: {', '.join(label_names)}")


if __name__ == "__main__":
    main()
