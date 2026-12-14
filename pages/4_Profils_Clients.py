import streamlit as st
from app.db.supabase_client import test_connection
from app.core.auth import require_consultant
from app.db.users_db import create_user, get_all_users
from app.db.profiles_db import (
    get_all_profiles, create_profile, update_profile,
    delete_profile, get_profiles_for_select
)
from app.db.metadata_db import get_cache_summary, delete_cache, save_metadata, save_reference_data
from app.core.bc_connector import test_bc_connection, get_bc_companies
from app.core.bc_metadata import read_bc_metadata, load_all_reference_data

require_consultant()
st.session_state.setdefault("active_page", "profiles")

st.markdown("""
<style>
    .profile-card { background:white;border:1px solid #E2E8F0;border-radius:10px;padding:16px 20px;margin-bottom:10px; }
    .profile-name { font-size:15px;font-weight:600;color:#1B3A6B;margin:0; }
    .profile-code { font-size:12px;color:#64748B;margin:2px 0 0; }
    .badge { display:inline-block;font-size:11px;font-weight:500;padding:2px 8px;border-radius:12px;margin-right:6px; }
    .badge-sector   { background:#EFF6FF;color:#2E6FBF; }
    .badge-bc-ok    { background:#E1F5EE;color:#0F6E56; }
    .badge-bc-none  { background:#F1F5F9;color:#64748B; }
    .badge-meta-ok  { background:#EEEDFE;color:#534AB7; }
    .section-bc { background:#F8FAFC;border:1px solid #E2E8F0;border-radius:8px;padding:16px;margin:12px 0; }
    .section-bc-title { font-size:13px;font-weight:600;color:#1B3A6B;margin:0 0 8px; }
    .meta-box { background:#EEEDFE;border:1px solid #C4B5FD;border-radius:8px;padding:12px 16px;margin:8px 0; }
    #MainMenu { visibility:hidden; } footer { visibility:hidden; }
</style>
""", unsafe_allow_html=True)

st.markdown("# 👥 Profils Clients")
st.markdown("Gérez les profils clients et leurs credentials BC.")
st.markdown("---")

connected, msg = test_connection()
if not connected:
    st.error(f"❌ Base de données non connectée : {msg}")
    st.stop()

for key, default in [("confirm_delete",None),("edit_profile",None),("bc_test_result",{}),("companies_list",{})]:
    if key not in st.session_state:
        st.session_state[key] = default

tab1, tab2, tab3 = st.tabs(["👥 Mes profils", "➕ Nouveau profil", "👤 Utilisateurs"])


# ════════════════════════════════════════════════════════════════════════════
# FONCTION METADATA
# ════════════════════════════════════════════════════════════════════════════
def charger_metadata(code, tenant_id, client_id, client_secret, environment, company_id,
                      auth_mode="client_credentials", username="", password=""):
    progress = st.progress(0, text="Lecture de la metadata BC...")
    total = 0

    progress.progress(10, text="Lecture des définitions de champs...")
    meta = read_bc_metadata(tenant_id, client_id, client_secret, environment, auth_mode, username, password)
    if meta["success"]:
        entities = meta["entities"]
        for i, (name, data) in enumerate(entities.items()):
            pct = 10 + int((i / max(len(entities), 1)) * 40)
            progress.progress(pct, text=f"Entité : {name}")
            ok, _ = save_metadata(
                code, company_id, name, "data", data.get("fields", [])
            )
            if ok:
                total += 1

    progress.progress(55, text="Chargement tables de référence...")
    ref_data = load_all_reference_data(
        tenant_id, client_id, client_secret, environment, company_id,
        auth_mode, username, password
    )
    for i, (path, info) in enumerate(ref_data.items()):
        pct = 55 + int((i / max(len(ref_data), 1)) * 40)
        progress.progress(pct, text=f"Référence : {info['label']}")
        ok, _ = save_reference_data(
            code, company_id, path, info["label"], info["data"], info["count"]
        )
        if ok:
            total += 1

    progress.progress(100, text="Terminé !")
    cache = get_cache_summary(code, company_id)
    st.success(
        f"✅ Metadata chargée — "
        f"{cache['data']} entités · "
        f"{cache['reference']} tables de référence"
    )
    st.rerun()


# ════════════════════════════════════════════════════════════════════════════
# TAB 1 — LISTE
# ════════════════════════════════════════════════════════════════════════════
with tab1:
    profiles = get_all_profiles()
    if not profiles:
        st.info("Aucun profil. Utilisez **'Nouveau profil'** pour commencer.")
    else:
        st.markdown(f"**{len(profiles)} profil(s)**")
        st.markdown("---")

        for profile in profiles:
            code   = profile.get("code", "")
            has_bc = bool(
                profile.get("bc_tenant_id")
                and profile.get("bc_client_id")
                and profile.get("bc_client_secret")
            )

            col_info, col_actions = st.columns([7, 3])
            with col_info:
                s_badge      = f'<span class="badge badge-sector">{profile.get("sector","")}</span>' if profile.get("sector") else ""
                b_badge      = '<span class="badge badge-bc-ok">🔌 BC configuré</span>' if has_bc else '<span class="badge badge-bc-none">⚙️ BC non configuré</span>'
                company_name = profile.get("bc_company_name", "")
                bc_info      = (
                    f'<span style="font-size:11px;color:#94A3B8">'
                    f'{profile.get("bc_url","")}'
                    f'{" · " + profile.get("bc_environment","") if profile.get("bc_environment") else ""}'
                    f'{" · 🏢 " + company_name if company_name else ""}'
                    f'</span>'
                ) if profile.get("bc_url") else ""
                st.markdown(
                    f'<div class="profile-card">'
                    f'<p class="profile-name">{profile.get("name","")}</p>'
                    f'<p class="profile-code">Code : {code}</p>'
                    f'<div style="margin-top:8px">{s_badge}{b_badge}</div>'
                    f'{"<div style=margin-top:4px>" + bc_info + "</div>" if bc_info else ""}'
                    f'</div>',
                    unsafe_allow_html=True
                )

            with col_actions:
                st.markdown("<div style='padding-top:14px'>", unsafe_allow_html=True)
                # RÉVISÉ (24/08/2026) — demande Rami : icône seule (pas de texte
                # "Éditer"), et les 2 boutons de même taille — l'ancienne mise en
                # page (3 colonnes, dont une vide) laissait "✏️ Éditer" plus
                # large que "🗑️" à cause du texte en plus. 2 colonnes égales,
                # icônes seules des deux côtés.
                c2, c3 = st.columns(2)
                with c2:
                    if st.button("✏️", key=f"edit_{code}", use_container_width=True, help="Modifier"):
                        st.session_state.edit_profile   = code
                        st.session_state.bc_test_result = {}
                        st.session_state.companies_list = {}
                with c3:
                    if st.button("🗑️", key=f"del_{code}", use_container_width=True, help="Supprimer"):
                        st.session_state.confirm_delete = code
                st.markdown("</div>", unsafe_allow_html=True)

            if st.session_state.edit_profile == code:
                with st.expander(f"✏️ Modifier — {profile.get('name','')}", expanded=True):
                    ec1, ec2 = st.columns(2)
                    with ec1:
                        e_name   = st.text_input("Nom client",   value=profile.get("name",""),   key=f"e_name_{code}")
                        e_sector = st.text_input("Secteur",       value=profile.get("sector",""), key=f"e_sector_{code}")
                        langs    = ["Français","Anglais","Arabe","Autre"]
                        cur_lang = profile.get("data_language", "Français")
                        e_lang   = st.selectbox(
                            "Langue", langs,
                            index=langs.index(cur_lang) if cur_lang in langs else 0,
                            key=f"e_lang_{code}"
                        )
                    with ec2:
                        e_url = st.text_input(
                            "URL BC", value=profile.get("bc_url",""),
                            placeholder="https://abc.businesscentral.dynamics.com",
                            key=f"e_url_{code}"
                        )
                        e_env = st.text_input(
                            "Environnement BC", value=profile.get("bc_environment",""),
                            placeholder="Production, Sandbox",
                            key=f"e_env_{code}"
                        )

                    st.markdown('<div class="section-bc"><p class="section-bc-title">🔌 Credentials BC</p>', unsafe_allow_html=True)
                    st.caption("Ces 3 informations sont spécifiques à ce client.")
                    bc1, bc2, bc3 = st.columns(3)
                    with bc1:
                        e_tenant = st.text_input(
                            "Tenant ID", value=profile.get("bc_tenant_id",""),
                            placeholder="xxxx-xxxx-xxxx", type="password",
                            key=f"e_tenant_{code}",
                            help="BC : Aide → Signaler un problème → ID abonné Entra"
                        )
                    with bc2:
                        e_client_id = st.text_input(
                            "Client ID", value=profile.get("bc_client_id",""),
                            placeholder="xxxx-xxxx-xxxx", type="password",
                            key=f"e_cid_{code}"
                        )
                    with bc3:
                        e_secret = st.text_input(
                            "Client Secret", value=profile.get("bc_client_secret",""),
                            placeholder="Valeur secret", type="password",
                            key=f"e_secret_{code}"
                        )

                    # AJOUTÉ (11/12/2026) — demande Rami : mode d'authentification
                    # choisi par profil, pas par défaut. Les profils déjà en
                    # Client Credentials (ex. AGRODJO) ne changent pas — ce
                    # mode reste la valeur par défaut tant qu'on ne choisit pas
                    # explicitement l'autre. Password Credentials (ROPC) sert
                    # de contournement temporaire sur les environnements où le
                    # permission set de l'app n'a pas encore été assigné (voir
                    # Page 50395 Talan QC Packages API, 403 constaté 02/12/2026).
                    _auth_modes      = {"Client Credentials (application)": "client_credentials", "Password Credentials (utilisateur BC)": "password_credentials"}
                    _auth_modes_rev  = {v: k for k, v in _auth_modes.items()}
                    _cur_auth_mode   = profile.get("bc_auth_mode") or "client_credentials"
                    e_auth_mode_label = st.selectbox(
                        "Mode d'authentification",
                        list(_auth_modes.keys()),
                        index=list(_auth_modes.values()).index(_cur_auth_mode) if _cur_auth_mode in _auth_modes.values() else 0,
                        key=f"e_authmode_{code}",
                        help="Password Credentials contourne temporairement un 403 BC en attendant l'assignation du permission set à l'utilisateur applicatif."
                    )
                    e_auth_mode = _auth_modes[e_auth_mode_label]
                    e_username, e_password = "", ""
                    if e_auth_mode == "password_credentials":
                        bcu1, bcu2 = st.columns(2)
                        with bcu1:
                            e_username = st.text_input(
                                "Username BC", value=profile.get("bc_username",""),
                                placeholder="utilisateur@tenant.onmicrosoft.com",
                                key=f"e_username_{code}"
                            )
                        with bcu2:
                            e_password = st.text_input(
                                "Password BC", value=profile.get("bc_password",""),
                                type="password", key=f"e_password_{code}",
                                help="Compte utilisateur réel — ne fonctionne pas si le MFA est actif dessus."
                            )

                    col_test, col_result = st.columns([2, 5])
                    with col_test:
                        if st.button("🔌 Tester la connexion", key=f"test_{code}", use_container_width=True):
                            missing = [
                                f for f, v in [
                                    ("Tenant ID", e_tenant),
                                    ("Client ID", e_client_id),
                                    ("Secret",    e_secret),
                                ]
                                if not str(v or "").strip()
                            ]
                            if e_auth_mode == "password_credentials":
                                missing += [
                                    f for f, v in [("Username", e_username), ("Password", e_password)]
                                    if not str(v or "").strip()
                                ]
                            if missing:
                                st.session_state.bc_test_result[code] = (False, f"Manquants : {', '.join(missing)}")
                                st.session_state.companies_list[code]  = []
                            else:
                                with st.spinner("Test..."):
                                    ok_t, msg_t = test_bc_connection(
                                        str(e_tenant).strip(), str(e_client_id).strip(),
                                        str(e_secret).strip(), str(e_env or "").strip(),
                                        e_auth_mode, str(e_username).strip(), str(e_password)
                                    )
                                st.session_state.bc_test_result[code] = (ok_t, msg_t)
                                if ok_t:
                                    st.session_state.companies_list[code] = get_bc_companies(
                                        str(e_tenant).strip(), str(e_client_id).strip(),
                                        str(e_secret).strip(), str(e_env or "").strip(),
                                        e_auth_mode, str(e_username).strip(), str(e_password)
                                    )
                            st.rerun()
                    with col_result:
                        res = st.session_state.bc_test_result.get(code)
                        if res:
                            if res[0]: st.success(f"✅ {res[1]}")
                            else:      st.error(f"❌ {res[1]}")

                    # Sélection société
                    companies        = st.session_state.companies_list.get(code, [])
                    sel_company_name = profile.get("bc_company_name", "")
                    sel_company_id   = profile.get("bc_company_id",   "")

                    if companies:
                        st.markdown("---")
                        st.markdown("**🏢 Société BC par défaut**")
                        company_map      = {c.get("name", c.get("id","?")): c.get("id","") for c in companies}
                        names            = list(company_map.keys())
                        default_idx      = names.index(sel_company_name) if sel_company_name in names else 0
                        sel_company_name = st.selectbox("Société BC", names, index=default_idx, key=f"csel_{code}")
                        sel_company_id   = company_map.get(sel_company_name, "")
                    elif sel_company_name:
                        st.info(f"🏢 Société actuelle : **{sel_company_name}** — Testez la connexion pour changer.")

                    st.markdown("</div>", unsafe_allow_html=True)
                    e_notes = st.text_area(
                        "Notes", value=profile.get("notes",""),
                        height=68, key=f"e_notes_{code}"
                    )

                    cs, cc, cm, _ = st.columns([2, 2, 3, 3])
                    with cs:
                        if st.button("💾 Enregistrer", key=f"save_{code}", type="primary", use_container_width=True):
                            ok, err = update_profile(code, {
                                "name":             str(e_name or "").strip(),
                                "sector":           str(e_sector or "").strip(),
                                "data_language":    e_lang,
                                "bc_url":           str(e_url or "").strip(),
                                "bc_environment":   str(e_env or "").strip(),
                                "bc_tenant_id":     str(e_tenant or "").strip() or None,
                                "bc_client_id":     str(e_client_id or "").strip() or None,
                                "bc_client_secret": str(e_secret or "").strip() or None,
                                "bc_auth_mode":     e_auth_mode,
                                "bc_username":      str(e_username or "").strip() or None,
                                "bc_password":      str(e_password or "") or None,
                                "bc_company_id":    sel_company_id or None,
                                "bc_company_name":  sel_company_name or None,
                                "notes":            str(e_notes or "").strip(),
                            })
                            if ok:
                                st.success("✅ Profil mis à jour !")
                                st.session_state.edit_profile   = None
                                st.session_state.bc_test_result = {}
                                st.session_state.companies_list = {}
                                st.rerun()
                            else:
                                st.error(f"❌ {err}")
                    with cc:
                        if st.button("Annuler", key=f"cancel_{code}", use_container_width=True):
                            st.session_state.edit_profile   = None
                            st.session_state.bc_test_result = {}
                            st.session_state.companies_list = {}
                            st.rerun()
                    with cm:
                        can_load = bool(
                            str(e_tenant or "").strip()
                            and str(e_client_id or "").strip()
                            and str(e_secret or "").strip()
                            and sel_company_id
                        )
                        if st.button(
                            "📋 Charger metadata BC", key=f"meta_{code}",
                            use_container_width=True, disabled=not can_load,
                            help="Lit les champs et tables de référence depuis BC"
                        ):
                            charger_metadata(
                                code,
                                str(e_tenant).strip(), str(e_client_id).strip(),
                                str(e_secret).strip(), str(e_env or "").strip(),
                                sel_company_id,
                                e_auth_mode, str(e_username).strip(), str(e_password)
                            )

                    # Statut cache — cloisonné par company_id
                    cache_now = get_cache_summary(code, sel_company_id)
                    if cache_now["total"] > 0:
                        col_cs, col_cb, _ = st.columns([3, 2, 5])
                        with col_cs:
                            st.success(f"✅ Metadata BC chargée — {cache_now['last_update']}")
                        with col_cb:
                            if st.button("🗑️ Vider le cache", key=f"clear_meta_{code}"):
                                ok, _ = delete_cache(code, sel_company_id)
                                if ok: st.rerun()

            if st.session_state.confirm_delete == code:
                st.warning(f"⚠️ Supprimer **{profile.get('name','')}** ?")
                cy, cn, _ = st.columns([2, 2, 6])
                with cy:
                    if st.button("✅ Confirmer", key=f"yes_{code}", type="primary"):
                        ok, err = delete_profile(code)
                        if ok:
                            st.success("✅ Supprimé.")
                            st.session_state.confirm_delete = None
                            st.rerun()
                        else:
                            st.error(err)
                with cn:
                    if st.button("❌ Annuler", key=f"no_{code}"):
                        st.session_state.confirm_delete = None
                        st.rerun()


# ════════════════════════════════════════════════════════════════════════════
# TAB 2 — NOUVEAU PROFIL
# ════════════════════════════════════════════════════════════════════════════
with tab2:
    st.markdown("### Créer un nouveau profil client")
    nc1, nc2 = st.columns(2)
    with nc1:
        new_code   = st.text_input("Code client *", placeholder="CLT-ABC-001",          key="new_code")
        new_name   = st.text_input("Nom client *",  placeholder="ABC Distribution SARL", key="new_name")
        new_sector = st.text_input("Secteur",        placeholder="Distribution B2B",      key="new_sector")
        new_lang   = st.selectbox("Langue", ["Français","Anglais","Arabe","Autre"],       key="new_lang")
    with nc2:
        new_url   = st.text_input(
            "URL BC", placeholder="https://abc.businesscentral.dynamics.com", key="new_url"
        )
        new_env   = st.text_input("Environnement BC", placeholder="Production, Sandbox", key="new_env")
        new_notes = st.text_area("Notes", height=68, key="new_notes")

    st.markdown("---")
    st.markdown('<div class="section-bc"><p class="section-bc-title">🔌 Credentials BC (optionnel)</p>', unsafe_allow_html=True)
    nb1, nb2, nb3 = st.columns(3)
    with nb1:
        new_tenant = st.text_input(
            "Tenant ID", placeholder="xxxx-xxxx", type="password",
            key="new_tenant", help="BC : Aide → Signaler un problème"
        )
    with nb2:
        new_client_id = st.text_input("Client ID", placeholder="xxxx-xxxx", type="password", key="new_client_id")
    with nb3:
        new_secret = st.text_input("Client Secret", placeholder="Valeur", type="password", key="new_secret")

    _new_auth_modes = {"Client Credentials (application)": "client_credentials", "Password Credentials (utilisateur BC)": "password_credentials"}
    new_auth_mode_label = st.selectbox(
        "Mode d'authentification", list(_new_auth_modes.keys()), key="new_authmode",
        help="Password Credentials contourne temporairement un 403 BC en attendant l'assignation du permission set à l'utilisateur applicatif."
    )
    new_auth_mode = _new_auth_modes[new_auth_mode_label]
    new_username, new_password = "", ""
    if new_auth_mode == "password_credentials":
        nbu1, nbu2 = st.columns(2)
        with nbu1:
            new_username = st.text_input("Username BC", placeholder="utilisateur@tenant.onmicrosoft.com", key="new_username")
        with nbu2:
            new_password = st.text_input("Password BC", type="password", key="new_password",
                                          help="Compte utilisateur réel — ne fonctionne pas si le MFA est actif dessus.")

    ct, cr = st.columns([2, 5])
    with ct:
        if st.button("🔌 Tester", key="test_new", use_container_width=True):
            missing = [
                f for f, v in [("Tenant", new_tenant), ("Client ID", new_client_id), ("Secret", new_secret)]
                if not str(v or "").strip()
            ]
            if new_auth_mode == "password_credentials":
                missing += [
                    f for f, v in [("Username", new_username), ("Password", new_password)]
                    if not str(v or "").strip()
                ]
            if missing:
                st.session_state.bc_test_result["new"] = (False, f"Manquants : {', '.join(missing)}")
            else:
                with st.spinner("Test..."):
                    ok_t, msg_t = test_bc_connection(
                        str(new_tenant).strip(), str(new_client_id).strip(),
                        str(new_secret).strip(), str(new_env or "").strip(),
                        new_auth_mode, str(new_username).strip(), str(new_password)
                    )
                st.session_state.bc_test_result["new"] = (ok_t, msg_t)
            st.rerun()
    with cr:
        res = st.session_state.bc_test_result.get("new")
        if res:
            if res[0]: st.success(f"✅ {res[1]}")
            else:      st.error(f"❌ {res[1]}")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("---")
    if st.button("💾 Créer le profil", type="primary", key="btn_create"):
        errors = []
        if not new_code or not new_code.strip(): errors.append("Code obligatoire.")
        if not new_name or not new_name.strip(): errors.append("Nom obligatoire.")
        for e in errors:
            st.error(e)
        if not errors:
            ok, err = create_profile({
                "code":             new_code.strip().upper(),
                "name":             new_name.strip(),
                "sector":           str(new_sector or "").strip(),
                "data_language":    new_lang,
                "bc_url":           str(new_url or "").strip(),
                "bc_environment":   str(new_env or "").strip(),
                "bc_tenant_id":     str(new_tenant or "").strip() or None,
                "bc_client_id":     str(new_client_id or "").strip() or None,
                "bc_client_secret": str(new_secret or "").strip() or None,
                "bc_auth_mode":     new_auth_mode,
                "bc_username":      str(new_username or "").strip() or None,
                "bc_password":      str(new_password or "") or None,
                "notes":            str(new_notes or "").strip(),
            })
            if ok:
                st.success(f"✅ Profil **{new_name}** créé !")
                st.session_state.bc_test_result = {}
                st.balloons()
                st.rerun()
            else:
                st.error(f"❌ {err}")


# ════════════════════════════════════════════════════════════════════════════
# TAB 3 — UTILISATEURS
# ════════════════════════════════════════════════════════════════════════════
with tab3:
    st.markdown("### 👤 Gestion des accès utilisateurs")
    st.caption("Créez les identifiants de connexion pour vos clients. Communiquez-leur username + mot de passe.")
    st.markdown("---")

    all_users = get_all_users()
    if all_users:
        st.markdown(f"**{len(all_users)} utilisateur(s)**")
        import pandas as pd
        df_users = [
            {
                "Username":      u.get("username", ""),
                "Nom affiché":   u.get("display_name", ""),
                "Rôle":          u.get("role", ""),
                "Profil client": u.get("profile_code", "") or "—",
                "Actif":         "✅" if u.get("active", True) else "❌",
                "Créé le":       u.get("created_at", "")[:10] if u.get("created_at") else "",
            }
            for u in all_users
        ]
        st.dataframe(pd.DataFrame(df_users), use_container_width=True, hide_index=True)
        st.markdown("---")
    else:
        st.info("Aucun utilisateur créé.")

    st.markdown("#### Créer un accès")
    profiles_list = get_all_profiles()

    u1, u2 = st.columns(2)
    with u1:
        new_username = st.text_input("Username *",                  placeholder="aquachiara", key="u_username")
        new_pwd      = st.text_input("Mot de passe *",              type="password",           key="u_pwd")
        new_pwd_conf = st.text_input("Confirmer le mot de passe *", type="password",           key="u_pwd2")
    with u2:
        new_display = st.text_input("Nom affiché *", placeholder="Aquachiara", key="u_display")
        new_role    = st.radio("Rôle", ["client", "consultant"], horizontal=True, key="u_role")
        if new_role == "client":
            profile_opts   = {f"{p['name']} ({p['code']})": p["code"] for p in profiles_list}
            profile_choice = st.selectbox("Profil client associé *", list(profile_opts.keys()), key="u_profile")
            profile_code   = profile_opts.get(profile_choice, "")
        else:
            profile_code = ""
            st.caption("Le consultant a accès à tous les clients.")

    if st.button("💾 Créer l'utilisateur", type="primary", key="btn_create_user"):
        errs = []
        if not new_username.strip(): errs.append("Username obligatoire.")
        if not new_pwd:              errs.append("Mot de passe obligatoire.")
        if new_pwd != new_pwd_conf:  errs.append("Les mots de passe ne correspondent pas.")
        if not new_display.strip():  errs.append("Nom affiché obligatoire.")
        if new_role == "client" and not profile_code:
            errs.append("Sélectionnez un profil client.")
        for e in errs:
            st.error(e)
        if not errs:
            ok, err = create_user(
                username=new_username.strip().lower(),
                password=new_pwd,
                role=new_role,
                display_name=new_display.strip(),
                profile_code=profile_code,
            )
            if ok:
                st.success(f"✅ Utilisateur **{new_username}** créé. Communiquez-lui ses identifiants.")
                # AJOUTÉ (20/10/2026) — demande Rami : vider le formulaire après
                # chaque création, pour en enchaîner plusieurs sans tout
                # réeffacer à la main. Les widgets sont déjà instanciés plus
                # haut dans CE run (valeurs encore utiles pour create_user()
                # ci-dessus) — Streamlit interdit une réassignation directe de
                # session_state[clé] sur une clé de widget déjà instanciée dans
                # le run courant, mais autorise `del` (même pattern que
                # reset_session() dans 2_Sessions_Integration.py) : le rerun
                # qui suit réinstancie chaque widget sur sa valeur par défaut.
                for k in ("u_username", "u_pwd", "u_pwd2", "u_display", "u_role", "u_profile"):
                    if k in st.session_state:
                        del st.session_state[k]
                st.rerun()
            else:
                st.error(f"❌ {err}")