from __future__ import annotations

import io
from datetime import date

import requests
import pandas as pd
import streamlit as st

st.set_page_config(page_title="CVAT Dashboard", page_icon="🏷️", layout="wide")

STATUS_COLORS = {
    "completed":  "#28a745",
    "validation": "#0d6efd",
    "annotation": "#dc3545",
}

STATUS_EMOJI = {
    "completed":  "🟢",
    "validation": "🔵",
    "annotation": "🔴",
}

STATUS_PATCH: dict[str, dict] = {
    "completed":  {"stage": "acceptance",  "state": "completed"},
    "annotation": {"stage": "annotation",  "state": "new"},
    "validation": {"stage": "validation"},
}


# ── Helpers ────────────────────────────────────────────────────────────────

def update_job_status(
    session: requests.Session, base: str, job_id: int, new_status: str, org_slug: str
) -> None:
    payload = STATUS_PATCH.get(new_status)
    if payload is None:
        raise ValueError(f"Statut inconnu : {new_status}")
    resp = session.patch(
        f"{base}/api/jobs/{job_id}",
        json=payload,
        params={"org": org_slug},
    )
    resp.raise_for_status()


def assign_job(
    session: requests.Session, base: str, job_id: int, user_id: int, org_slug: str
) -> None:
    resp = session.patch(
        f"{base}/api/jobs/{job_id}",
        json={"assignee_id": user_id},
        params={"org": org_slug},
    )
    if resp.status_code == 403:
        # Retry without org context — some CVAT setups are more permissive without it
        resp = session.patch(
            f"{base}/api/jobs/{job_id}",
            json={"assignee_id": user_id},
        )
    if resp.status_code == 403:
        raise PermissionError(
            "Permissions insuffisantes pour assigner ce job. "
            "Un rôle Superviseur ou Mainteneur est requis dans l'organisation CVAT."
        )
    resp.raise_for_status()


def to_excel(df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    df.to_excel(buf, index=False, engine="openpyxl")
    return buf.getvalue()


def _paginate(session: requests.Session, url: str, params: dict) -> list[dict]:
    items: list[dict] = []
    while url:
        resp = session.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()
        items.extend(data.get("results", []))
        url    = data.get("next")
        params = None
    return items


def job_web_url(base: str, task_id: int, job_id: int) -> str:
    return f"{base}/tasks/{task_id}/jobs/{job_id}"


def highlight_status(val: str) -> str:
    color = STATUS_COLORS.get(val)
    if color:
        return f"background-color: {color}; color: white; font-weight: bold"
    return ""


# ── Login ──────────────────────────────────────────────────────────────────

if "session" not in st.session_state:
    st.session_state.session = None

if st.session_state.session is None:
    st.title("🏷️ CVAT — Connexion")
    _, col, _ = st.columns([1, 1.5, 1])
    with col:
        with st.form("login"):
            #url_val  = st.text_input("URL CVAT", "https://app.cvat.ai")
            url_val  = st.text_input("URL CVAT", "https://cvat.ncp.l2r-release.com")
            user_val = st.text_input("Identifiant")
            pass_val = st.text_input("Mot de passe", type="password")
            go = st.form_submit_button("Se connecter", use_container_width=True)
        if go:
            try:
                s = requests.Session()
                r = s.post(
                    f"{url_val.rstrip('/')}/api/auth/login",
                    json={"username": user_val, "password": pass_val},
                )
                r.raise_for_status()
                s.headers["Authorization"] = f"Token {r.json()['key']}"
                st.cache_data.clear()
                st.session_state.session  = s
                st.session_state.cvat_url = url_val.rstrip("/")
                st.rerun()
            except requests.HTTPError as e:
                st.error(f"Identifiants invalides ({e.response.status_code})")
            except Exception as e:
                st.error(f"Erreur de connexion : {e}")
    st.stop()

session: requests.Session = st.session_state.session
BASE:    str              = st.session_state.cvat_url


# ── Cached fetchers ────────────────────────────────────────────────────────

@st.cache_data(ttl=300)
def fetch_orgs(_session: requests.Session, base: str) -> list[dict]:
    resp = _session.get(f"{base}/api/organizations")
    resp.raise_for_status()
    return resp.json().get("results", [])


@st.cache_data(ttl=60)
def fetch_projects(_session: requests.Session, base: str, org_slug: str) -> list[dict]:
    return _paginate(_session, f"{base}/api/projects", {"page_size": 50, "org": org_slug})


@st.cache_data(ttl=30)
def fetch_jobs_by_project(
    _session: requests.Session, base: str, project_id: int, org_slug: str
) -> list[dict]:
    return _paginate(
        _session, f"{base}/api/jobs",
        {"page_size": 100, "project_id": project_id, "org": org_slug},
    )


@st.cache_data(ttl=30)
def fetch_all_jobs(
    _session: requests.Session, base: str, org_slug: str, status: str = ""
) -> list[dict]:
    params: dict = {"page_size": 100, "org": org_slug}
    if status:
        params["status"] = status
    return _paginate(_session, f"{base}/api/jobs", params)


@st.cache_data(ttl=60)
def fetch_job_by_id(_session: requests.Session, base: str, job_id: int) -> dict | None:
    resp = _session.get(f"{base}/api/jobs/{job_id}")
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=3600)
def fetch_current_user(_session: requests.Session, base: str) -> dict:
    resp = _session.get(f"{base}/api/users/self")
    resp.raise_for_status()
    return resp.json()


current_user: dict = fetch_current_user(session, BASE)


# ── Sidebar ────────────────────────────────────────────────────────────────

with st.sidebar:
    st.title("🏷️ CVAT")

    if st.button("🚪 Déconnexion", use_container_width=True):
        del st.session_state.session
        del st.session_state.cvat_url
        st.cache_data.clear()
        st.rerun()

    st.divider()

    orgs = fetch_orgs(session, BASE)
    if not orgs:
        st.error("Aucune organisation trouvée.")
        st.stop()

    org_map  = {o["name"]: o for o in orgs}
    org_name = st.selectbox("Organisation", list(org_map.keys()))
    org      = org_map[org_name]

    projects = fetch_projects(session, BASE, org["slug"])
    proj_map = {p["name"]: p for p in sorted(projects, key=lambda p: p["name"])}

    proj_name = st.selectbox("Projet", list(proj_map.keys()) or ["—"])
    project   = proj_map.get(proj_name)
    if project:
        st.caption(f"ID projet : {project['id']}")

    st.divider()
    if st.button("🔄 Rafraîchir", use_container_width=True):
        fetch_jobs_by_project.clear()
        fetch_all_jobs.clear()
        st.rerun()

    # ── Recherche job → tâche ──────────────────────────────────────────────
    st.divider()
    st.subheader("🔍 Recherche job")
    job_id_input = st.number_input(
        "Numéro de job", min_value=1, step=1, value=None, placeholder="ex: 3934832"
    )
    if job_id_input:
        with st.spinner("Recherche…"):
            found = fetch_job_by_id(session, BASE, int(job_id_input))
        if found is None:
            st.error(f"Job {int(job_id_input)} introuvable.")
        else:
            st.success(f"Job **{found['id']}**")
            st.markdown(f"- **Tâche** : {found['task_name']}")
            st.markdown(f"- **ID tâche** : `{found['task_id']}`")
            st.markdown(f"- **Projet** : {found.get('project_name', '—')} (`{found.get('project_id', '—')}`)")
            st.markdown(f"- **Statut** : {found['status']}")
            st.markdown(f"- **Images** : {found['frame_count']}")
            st.link_button(
                "Ouvrir dans CVAT",
                job_web_url(BASE, found["task_id"], found["id"]),
                use_container_width=True,
            )


# ── Tabs ───────────────────────────────────────────────────────────────────

tab_project, tab_all = st.tabs(["📁 Projet", "📋 Tous les jobs"])


# ── Tab Projet ─────────────────────────────────────────────────────────────

with tab_project:
    if not project:
        st.warning("Aucun projet disponible.")
    else:
        with st.spinner("Chargement des jobs du projet…"):
            jobs = fetch_jobs_by_project(session, BASE, project["id"], org["slug"])

        if not jobs:
            st.warning("Aucun job trouvé pour ce projet.")
        else:
            total_images     = sum(j["frame_count"] for j in jobs)
            completed_jobs   = [j for j in jobs if j["status"] == "completed"]
            annotated_images = sum(j["frame_count"] for j in completed_jobs)
            remaining_images = total_images - annotated_images
            pct              = annotated_images / total_images if total_images else 0

            st.subheader(proj_name)
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Images totales",   f"{total_images:,}")
            c2.metric("Images annotées",  f"{annotated_images:,}")
            c3.metric("Images restantes", f"{remaining_images:,}")
            c4.metric("Jobs complétés",   f"{len(completed_jobs)} / {len(jobs)}")
            st.progress(pct, text=f"Progression : {pct:.1%}")

            st.divider()

            statuses = ["tous"] + sorted({j["status"] for j in jobs})
            cf, cs, cd = st.columns([2, 2, 2])
            sel_status  = cf.selectbox("Filtrer par statut", statuses, key="proj_status")
            sort_col    = cs.selectbox("Trier par", ["Statut", "Tâche", "Images", "Job ID"], key="proj_sort")

            rows = [{
                "●":           STATUS_EMOJI.get(j["status"], "⚪"),
                "Job ID":      j["id"],
                "Tâche":       j["task_name"],
                "Statut":      j["status"],
                "State":       j.get("state", "—"),
                "Images":      j["frame_count"],
                "Frame début": j["start_frame"],
                "Frame fin":   j["stop_frame"],
                "Assigné à":   (j["assignee"] or {}).get("username", "—"),
                "Mis à jour":  j["updated_date"][:10],
                "Lien":        job_web_url(BASE, j["task_id"], j["id"]),
                "📌":           False,
            } for j in jobs]

            df = pd.DataFrame(rows)
            if sel_status != "tous":
                df = df[df["Statut"] == sel_status]
            df = df.sort_values([sort_col, "Job ID"], ascending=[False, True]).reset_index(drop=True)

            filename = f"{proj_name}_{date.today().strftime('%Y%m%d')}.xlsx"
            cd.download_button(
                "💾 Exporter Excel",
                data=to_excel(df.drop(columns=["●", "Lien", "📌"])),
                file_name=filename,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

            if st.session_state.get("assign_success_proj"):
                msg = st.session_state.pop("assign_success_proj")
                st.success(msg["text"])
                st.components.v1.html(
                    f'<script>window.open("{msg["url"]}", "_blank", "noopener,noreferrer");</script>',
                    height=0,
                )
                st.link_button("↗ Ouvrir dans CVAT (si bloqué par le navigateur)", msg["url"])

            edited_df = st.data_editor(
                df,
                use_container_width=True,
                hide_index=True,
                height=500,
                num_rows="fixed",
                column_config={
                    "●": st.column_config.TextColumn("", width="small"),
                    "Statut": st.column_config.SelectboxColumn(
                        "Statut",
                        options=["annotation", "validation", "completed"],
                        required=True,
                        width="small",
                    ),
                    "Lien": st.column_config.LinkColumn("Lien CVAT", display_text="Ouvrir ↗"),
                    "📌": st.column_config.CheckboxColumn(
                        "📌 S'assigner",
                        width="small",
                        help="Cocher pour s'assigner ce job",
                        default=False,
                    ),
                },
                disabled=["●", "Job ID", "Tâche", "State", "Images", "Frame début", "Frame fin",
                          "Assigné à", "Mis à jour", "Lien"],
            )

            newly_assigned = edited_df["📌"]
            if newly_assigned.any():
                row = edited_df[newly_assigned].iloc[0]
                job_id = int(row["Job ID"])
                url = row["Lien"]
                try:
                    assign_job(session, BASE, job_id, current_user["id"], org["slug"])
                    st.session_state["assign_success_proj"] = {
                        "text": f"Job **{job_id}** assigné à **{current_user['username']}**",
                        "url": url,
                    }
                    fetch_jobs_by_project.clear()
                    st.rerun()
                except PermissionError as e:
                    st.error(str(e))
                except Exception as e:
                    st.error(f"Erreur assignation job {job_id} : {e}")

            changed = df["Statut"] != edited_df["Statut"]
            if changed.any():
                row = edited_df[changed].iloc[0]
                job_id = int(row["Job ID"])
                new_st = row["Statut"]
                try:
                    update_job_status(session, BASE, job_id, new_st, org["slug"])
                    st.success(f"Job {job_id} mis à jour → **{new_st}**")
                    fetch_jobs_by_project.clear()
                    st.rerun()
                except Exception as e:
                    st.error(f"Erreur mise à jour job {job_id} : {e}")

            st.caption(f"{len(df)} job(s) sur {len(jobs)} au total.")


# ── Tab Tous les jobs ──────────────────────────────────────────────────────

with tab_all:
    st.subheader("Tous les jobs")

    cf2, cd2 = st.columns([2, 2])
    all_status = cf2.selectbox(
        "Filtrer par statut",
        ["", "annotation", "validation", "completed"],
        format_func=lambda x: "tous" if x == "" else x,
        key="all_status",
    )

    with st.spinner("Chargement de tous les jobs…"):
        all_jobs = fetch_all_jobs(session, BASE, org["slug"], all_status)

    if not all_jobs:
        st.info("Aucun job trouvé.")
    else:
        all_rows = [{
            "Job ID":     j["id"],
            "Projet":     j.get("project_name", "—"),
            "Tâche":      j["task_name"],
            "Statut":     j["status"],
            "State":      j.get("state", "—"),
            "Images":     j["frame_count"],
            "Assigné à":  (j["assignee"] or {}).get("username", "—"),
            "Mis à jour": j["updated_date"][:10],
            "Lien":       job_web_url(BASE, j["task_id"], j["id"]),
            "📌":          False,
        } for j in all_jobs]

        df_all = (
            pd.DataFrame(all_rows)
            .sort_values(["Statut", "Job ID"], ascending=[False, True])
            .reset_index(drop=True)
        )

        all_filename = f"tous_jobs_{org_name}_{date.today().strftime('%Y%m%d')}.xlsx"
        cd2.download_button(
            "💾 Exporter Excel",
            data=to_excel(df_all.drop(columns=["Lien", "📌"])),
            file_name=all_filename,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

        if st.session_state.get("assign_success_all"):
            msg = st.session_state.pop("assign_success_all")
            st.success(msg["text"])
            st.components.v1.html(
                f'<script>window.open("{msg["url"]}", "_blank", "noopener,noreferrer");</script>',
                height=0,
            )
            st.link_button("↗ Ouvrir dans CVAT (si bloqué par le navigateur)", msg["url"])

        edited_df_all = st.data_editor(
            df_all,
            use_container_width=True,
            hide_index=True,
            height=600,
            num_rows="fixed",
            column_config={
                "Lien": st.column_config.LinkColumn("Lien CVAT", display_text="Ouvrir ↗"),
                "📌": st.column_config.CheckboxColumn(
                    "📌 S'assigner",
                    width="small",
                    help="Cocher pour s'assigner ce job",
                    default=False,
                ),
            },
            disabled=["Job ID", "Projet", "Tâche", "Statut", "State", "Images",
                      "Assigné à", "Mis à jour", "Lien"],
        )
        st.caption(f"{len(df_all)} job(s) au total.")

        newly_assigned_all = edited_df_all["📌"]
        if newly_assigned_all.any():
            row = edited_df_all[newly_assigned_all].iloc[0]
            job_id = int(row["Job ID"])
            url = row["Lien"]
            try:
                assign_job(session, BASE, job_id, current_user["id"], org["slug"])
                st.session_state["assign_success_all"] = {
                    "text": f"Job **{job_id}** assigné à **{current_user['username']}**",
                    "url": url,
                }
                fetch_all_jobs.clear()
                st.rerun()
            except PermissionError as e:
                st.error(str(e))
            except Exception as e:
                st.error(f"Erreur assignation job {job_id} : {e}")
