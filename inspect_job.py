"""
Pour chaque job d'un projet, récupère :
- métadonnées de la première frame (nom, dimensions)
- tags CVAT sur cette frame avec attributs résolus (label name, attr name)
- thumbnail de la première image

Usage :
    python inspect_job.py                      # tous les jobs du projet par défaut
    python inspect_job.py --project 392646     # projet spécifique
    python inspect_job.py --job 3919463        # un seul job
    python inspect_job.py --save-images        # enregistre les thumbnails dans ./thumbnails/
"""
from __future__ import annotations

import argparse
import io
import json
import os
from pathlib import Path

import requests
from PIL import Image

CVAT_URL  = os.getenv("CVAT_URL",      "https://app.cvat.ai")
CVAT_USER = os.getenv("CVAT_USER",     "sandrine.chateau@logiroad-center.com")
CVAT_PASS = os.getenv("CVAT_PASSWORD", "Cvat2Combronde63!")
ORG_SLUG  = os.getenv("CVAT_ORG",      "Logiroad")


# ── Auth ───────────────────────────────────────────────────────────────────

def make_session() -> requests.Session:
    s = requests.Session()
    r = s.post(f"{CVAT_URL}/api/auth/login",
               json={"username": CVAT_USER, "password": CVAT_PASS})
    r.raise_for_status()
    s.headers["Authorization"] = f"Token {r.json()['key']}"
    return s


# ── Helpers ────────────────────────────────────────────────────────────────

def paginate(session: requests.Session, url: str, params: dict) -> list[dict]:
    items: list[dict] = []
    while url:
        r = session.get(url, params=params)
        r.raise_for_status()
        data = r.json()
        items.extend(data.get("results", []))
        url  = data.get("next")
        params = None
    return items


def build_label_map(session: requests.Session, job_id: int) -> dict[int, dict]:
    """Retourne {label_id: {name, attrs: {spec_id: attr_name}}}."""
    labels = paginate(session, f"{CVAT_URL}/api/labels",
                      {"job_id": job_id, "org": ORG_SLUG})
    return {
        lb["id"]: {
            "name":  lb["name"],
            "attrs": {a["id"]: a["name"] for a in lb.get("attributes", [])},
        }
        for lb in labels
    }


# ── Core functions ─────────────────────────────────────────────────────────

def get_first_frame_meta(session: requests.Session, job_id: int) -> dict:
    """Retourne les métadonnées de la première frame du job."""
    r = session.get(f"{CVAT_URL}/api/jobs/{job_id}/data/meta")
    r.raise_for_status()
    meta   = r.json()
    frames = meta.get("frames", [])
    if not frames:
        return {}
    f = frames[0]
    return {
        "name":   f["name"],
        "width":  f["width"],
        "height": f["height"],
    }


def get_first_frame_tags(
    session: requests.Session, job_id: int, start_frame: int
) -> list[dict]:
    """Retourne les tags CVAT sur la première frame, avec noms résolus."""
    ann         = session.get(f"{CVAT_URL}/api/jobs/{job_id}/annotations").json()
    label_map   = build_label_map(session, job_id)
    frame_tags  = [t for t in ann.get("tags", []) if t["frame"] == start_frame]

    result = []
    for t in frame_tags:
        lb_info = label_map.get(t["label_id"], {})
        attrs   = lb_info.get("attrs", {})
        result.append({
            "label":      lb_info.get("name", f"label_{t['label_id']}"),
            "source":     t.get("source", ""),
            "attributes": {
                attrs.get(a["spec_id"], f"spec_{a['spec_id']}"): a["value"]
                for a in t.get("attributes", [])
            },
        })
    return result


def get_first_frame_image(session: requests.Session, job_id: int, start_frame: int) -> bytes:
    """Télécharge la première frame du job (compressed). number = frame absolue dans la tâche."""
    r = session.get(
        f"{CVAT_URL}/api/jobs/{job_id}/data",
        params={"type": "frame", "number": start_frame, "quality": "compressed"},
    )
    r.raise_for_status()
    return r.content


def inspect_job(session: requests.Session, job: dict, save_images: bool = False) -> dict:
    """Agrège toutes les infos d'un job."""
    job_id      = job["id"]
    start_frame = job["start_frame"]

    frame_meta  = get_first_frame_meta(session, job_id)
    tags        = get_first_frame_tags(session, job_id, start_frame)

    result = {
        "job_id":      job_id,
        "task_name":   job["task_name"],
        "project":     job.get("project_name", ""),
        "status":      job["status"],
        "frame_count": job["frame_count"],
        "start_frame": start_frame,
        "first_frame": frame_meta,
        "tags":        tags,
        "image_path":  None,
    }

    if save_images:
        img_bytes = get_first_frame_image(session, job_id, start_frame)
        img       = Image.open(io.BytesIO(img_bytes))
        out_dir   = Path("thumbnails")
        out_dir.mkdir(exist_ok=True)
        path      = out_dir / f"job_{job_id}_frame0.jpg"
        img.save(path)
        result["image_path"] = str(path)

    return result


# ── Printers ───────────────────────────────────────────────────────────────

def print_job_info(info: dict) -> None:
    print(f"\n{'─' * 60}")
    print(f"Job {info['job_id']}  |  {info['task_name']}  |  {info['status']}")
    print(f"Projet : {info['project']}  |  {info['frame_count']} frames")

    ff = info["first_frame"]
    if ff:
        print(f"\nPremière frame :")
        print(f"  Nom       : {ff.get('name', '—')}")
        print(f"  Dimensions: {ff.get('width')}×{ff.get('height')} px")

    if info["tags"]:
        print(f"\nTags CVAT ({len(info['tags'])}) :")
        for tag in info["tags"]:
            print(f"  [{tag['label']}] (source: {tag['source']})")
            for k, v in tag["attributes"].items():
                print(f"    {k}: {v}")
    else:
        print("\nAucun tag sur la première frame.")

    if info["image_path"]:
        print(f"\nImage enregistrée : {info['image_path']}")


# ── Main ───────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project",     type=int, help="ID du projet")
    parser.add_argument("--job",         type=int, help="ID d'un job spécifique")
    parser.add_argument("--save-images", action="store_true")
    parser.add_argument("--json",        action="store_true", help="Sortie JSON")
    args = parser.parse_args()

    session = make_session()

    if args.job:
        job = session.get(f"{CVAT_URL}/api/jobs/{args.job}").json()
        jobs = [job]
    elif args.project:
        jobs = paginate(session, f"{CVAT_URL}/api/jobs",
                        {"page_size": 100, "project_id": args.project, "org": ORG_SLUG})
    else:
        # Projet de démo par défaut (cd48)
        jobs = paginate(session, f"{CVAT_URL}/api/jobs",
                        {"page_size": 5, "project_id": 392646, "org": ORG_SLUG})

    results = []
    for job in jobs:
        info = inspect_job(session, job, save_images=args.save_images)
        results.append(info)
        if not args.json:
            print_job_info(info)

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
