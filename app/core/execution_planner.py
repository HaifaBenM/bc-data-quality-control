from __future__ import annotations
from dataclasses import dataclass, field


_AL_TYPE_MAP: dict[str, str] = {
    "Text":      "Text",
    "Code":      "Text",
    "Integer":   "Integer",
    "Decimal":   "Decimal",
    "Boolean":   "Boolean",
    "Date":      "Date",
    # Time/DateTime/GUID : FldRef.Length() renvoie une taille de stockage
    # binaire AL (4/8/16), pas un nombre de caractères. Les mapper vers "Text"
    # déclenchait à tort le check de longueur Axe A (ex: GUID 38 car. > "max"
    # 16 alors que BC lui-même ne signale aucune erreur sur ces champs).
    # Type distinct volontaire pour ne matcher ni le check longueur
    # (py_type in ("Text", None)) ni aucun des elif de validation de type.
    "Time":      "Time",
    "DateTime":  "DateTime",
    "GUID":      "Guid",
    "Option":    "Option",
    "BigInteger":"Integer",
    "Blob":      None,
    "RecordID":  None,
}

_OPTION_VALUES: dict[str, dict[str, list[str]]] = {
    "18": {
        "Bloqué":      ["", " ", "Expédier", "Facture", "Tous", "Livraison", "Tout"],
        "Application": ["", " ", "Manuel", "Par date échéance", "Par date document"],
    },
    "23": {
        "Bloqué": ["", " ", "Paiement", "Facture", "Tous", "Tout"],
    },
    "27": {
        "Type": ["", " ", "Stock", "Service", "Hors stock"],
    },
    "15": {
        # "Validation" ajouté le 24/07/2026 : confirmé par test réel de Rami
        # — BC accepte cette valeur sans erreur sur les 350 comptes du fichier
        # réel, alors qu'elle était absente de cette liste (350 faux positifs
        # "Valeur Option non autorisée"). "Reportage" restait dans la liste
        # d'origine mais n'a JAMAIS été confirmée par un test réel — conservée
        # ici sans suppression (aucune instruction explicite de la retirer),
        # mais à vérifier avec Shema si elle correspond à une vraie valeur BC
        # ou si c'était une supposition erronée dès le départ.
        "Type compte":          ["", " ", "Validation", "Reportage", "Total", "Début total", "Fin total"],
        "Catégorie compte":     ["", " ", "Actif", "Passif", "Fonds propres",
                                 "Produits", "Charges", "Coût des marchandises"],
        "Type comptabilisation":["", " ", "Vente", "Achat"],
    },
    "9": {
        # AJOUTÉ (31/08/2026) — table Pays/Région jamais couverte jusqu'ici
        # (MDD-Pays est le premier fichier de ce domaine testé en
        # profondeur). Confirmé par comparaison directe avec les 278
        # erreurs BC réelles (export "Erreurs package config.", session
        # MDD-Pays) : les valeurs du fichier étaient en français
        # ("Ligne vide+Code Postal+Ville", "Début"...), correspondant aux
        # LIBELLÉS affichés dans une interface BC en français, alors que
        # BC exige les valeurs INTERNES anglaises à l'import — un champ
        # Option se stocke toujours par sa valeur de base, jamais sa
        # traduction. Valeurs exactes reprises telles quelles depuis le
        # message d'erreur BC lui-même ("Valid options are ...").
        "Format adresse":         ["", " ", "Post Code+City", "City+Post Code", "City+County+Post Code",
                                    "Blank Line+Post Code+City", "Post Code+City/County",
                                    "County/Post Code+City", "Custom"],
        "Format adresse contact": ["", " ", "First", "After Company Name", "Last"],
    },
}

_REQUIRED_FIELDS: dict[str, list[str]] = {
    "18": ["N°", "Nom", "Groupe compta. client", "Groupe compta. marché"],
    "23": ["N°", "Nom", "Groupe compta. fournisseur", "Groupe compta. marché"],
    # "Crédit carbone par unité" confirmé via comparaison erreurs BC réelles
    # (PKG003-Stock, session du 16/07/2026) : BC lève "Crédit GHG doit avoir
    # une valeur..." et légende l'erreur sur ce champ précis (pas "Crédit GHG"
    # le Boolean) sur 5/5 occurrences testées (items 1017, 1019, ACC001-3).
    "27": ["N°", "Unité de mesure de base", "Crédit carbone par unité"],
    "15": ["N°", "Nom", "Type compte"],
    "3":  ["Code"],
    "4":  ["Code"],
    "9":  ["Code"],
    # Table 13 = Vendeur/Acheteur (Salesperson/Purchaser). Le champ clé
    # obligatoire est "Code" (colonne A du fichier réel PKG001-Achat).
    # "Commercial" est un champ Boolean distinct (flag salesperson/purchaser),
    # pas le champ clé — confirmé sur PKG001_Achat.xlsx : "Code" vide sur les
    # 34 lignes correspondant exactement aux 34 erreurs BC, "Commercial"
    # contient 'false'/'true' partout où "Code" est renseigné. Fix précédent
    # (16/07/2026, session PKG001) ciblait "Commercial" à tort sur la seule
    # base de la légende de champ BC, qui était trompeuse ici.
    "13": ["Code"],
}

# Champs qui ne bloquent PAS l'import BC (pas de Mandatory=true déclenché par
# un Configuration Package) mais qui sont requis au moment de la
# comptabilisation (posting) — Gen. Posting Setup / Inventory Posting Setup
# vérifient la combinaison de groupes comptables uniquement lors d'une
# écriture de vente/achat/stock, pas à l'insertion de l'article. Confirmé
# empiriquement : items 1017/1019 importés par BC sans erreur malgré ces
# 3 champs vides (session du 16/07/2026, PKG003-Stock, 45 erreurs BC réelles
# ne mentionnent aucun de ces 3 champs). Anomalie Mineure/avisoire, pas
# bloquante — l'article existera mais sera inutilisable en comptabilisation
# tant que ces champs ne sont pas renseignés.
_POSTING_REQUIRED_FIELDS: dict[str, list[str]] = {
    "27": ["Description", "Groupe compta. stock", "Groupe compta. produit"],
}

# Champs numériques qui doivent être non-vides ET non-zéro (distinct de
# is_required : "0" n'est pas une valeur vide au sens générique, il faut un
# check dédié). Confirmé empiriquement le 16/07/2026 : BC lève "Crédit GHG
# doit avoir une valeur..." sur Article: N°=X pour tout article avec
# 'Crédit carbone par unité' = 0, sur 5/5 occurrences testées (1017, 1019,
# ACC001-3). BC légende l'erreur sur ce champ précis (pas le Boolean
# "Crédit GHG"). Non confirmé si conditionnel selon Type (Stock/Service/Hors
# stock) — comportement observé uniquement sur des articles Type=Stock.
_NONZERO_REQUIRED_FIELDS: dict[str, list[str]] = {
    "27": ["Crédit carbone par unité"],
}

_KEY_FIELD: dict[str, str] = {
    # Tables identifiées par "N°" (master data avec numérotation)
    "18": "N°", "23": "N°", "27": "N°", "15": "N°", "5050": "N°",
    # Tables identifiées par "Code" (référence/posting groups/dimensions)
    "3": "Code", "4": "Code", "9": "Code", "10": "Code", "204": "Code",
    # AJOUTÉ (20/08/2026) : tables manquantes qui retombaient à tort sur le
    # défaut "N°" (colonne inexistante sur ces onglets, donc N° fonctionnel
    # vide ou faux) — toutes identifiées par Code dans BC standard : groupes
    # comptables (91/92/93/94/5606/251/252/323/324/325), valeurs de
    # dimension (349), catégories d'articles (5722), codes de traçabilité
    # (6502). Confirmé par Rami le 20/08 : le champ doit être propre à
    # CHAQUE table, pas un défaut générique appliqué partout.
    "91": "Code", "92": "Code", "93": "Code", "94": "Code", "5606": "Code",
    "251": "Code", "252": "Code", "323": "Code", "324": "Code", "325": "Code",
    "349": "Code", "5722": "Code", "6502": "Code", "289": "Code", "308": "Code",
    "default": "N°",
}


def get_default_key_field(table_id: int) -> str:
    """AJOUTÉ (20/08/2026) — même table que ExecutionPlan.get_key_field(),
    exposée en fonction de module pour être utilisable SANS instancier un
    ExecutionPlan complet (ex. extraction de la mémoire inter-sessions à la
    sauvegarde d'une session, où aucun plan BC n'a forcément été chargé)."""
    return _KEY_FIELD.get(str(table_id), _KEY_FIELD["default"])


def resolve_key_field_in_columns(table_id: int, columns) -> str | None:
    """
    AJOUTÉ (20/08/2026) — filet de sécurité : si le champ clé configuré pour
    cette table (_KEY_FIELD) n'est en fait pas une colonne de CET onglet
    précis (dictionnaire incomplet, table non répertoriée, variation entre
    fichiers), essaie l'autre candidat usuel (N° <-> Code) avant d'abandonner.
    Retourne None si ni l'un ni l'autre n'existe — l'appelant doit alors
    afficher une valeur vide plutôt qu'une valeur fausse.
    """
    configured = get_default_key_field(table_id)
    if configured in columns:
        return configured
    alternate = "Code" if configured == "N°" else "N°"
    if alternate in columns:
        return alternate
    return None


@dataclass
class FieldMeta:
    field_name:    str
    al_type:       str
    py_type:       str | None
    max_length:    int
    is_required:         bool = False
    is_posting_required: bool = False
    is_nonzero_required: bool = False
    option_values: list[str] = field(default_factory=list)


@dataclass
class TablePlan:
    table_id:         int
    table_name:       str
    processing_order: int  = 1
    skip_triggers:    bool = False
    delete_before:    bool = False


# AJOUTÉ (26/08/2026) — demande Rami, cas réel Client/Ville : même bug déjà
# diagnostiqué et corrigé côté AL pour Fournisseur.Ville en juillet
# (GetRelationFieldId(), page 50102) — packageFields résout mal le numéro
# de champ d'une relation composite/filtrée (ex. TableRelation =
# "Post Code".City WHERE(Code=FIELD(...))) et retombe sur le champ 1
# ("Code", le code postal lui-même) au lieu du vrai champ ciblé ("City").
# Le fix AL de juillet ne couvrait QUE Fournisseur (table 23, champ
# "Ville") — Client (table 18) a son PROPRE champ "Ville" (numéro de champ
# différent), jamais couvert par cette exception. Plutôt que de dépendre
# d'une republication AL à chaque nouveau cas découvert, cette table
# d'exceptions vit ici côté Python (déployée par un simple git push,
# jamais bloquée par un oubli de republication d'extension côté BC) et
# prime sur la résolution packageFields normale.
_KNOWN_COMPOSITE_RELATION_FIXES: dict[tuple[int, str], int] = {
    (23, "Ville"): 2,   # Fournisseur.Ville -> "Post Code".City (déjà connu, dupliqué ici en filet de sécurité)
    (18, "Ville"): 2,   # Client.Ville -> "Post Code".City (nouveau, diagnostiqué 26/08 via comparaison erreurs BC réelles)
}


@dataclass
class ExecutionPlan:
    package_code:     str
    tables:           dict[int, TablePlan]            = field(default_factory=dict)
    fields:           dict[int, dict[str, bool]]      = field(default_factory=dict)
    fields_ref:       dict[int, dict[str, int]]       = field(default_factory=dict)
    fields_ref_field: dict[int, dict[str, int]]       = field(default_factory=dict)
    fields_meta:      dict[int, dict[str, FieldMeta]] = field(default_factory=dict)
    source:           str = "default"

    def skip_triggers_for(self, table_id: int) -> bool:
        t = self.tables.get(table_id)
        return t.skip_triggers if t else False

    def validate_field_for(self, table_id: int, field_name: str) -> bool:
        tbl = self.fields.get(table_id)
        if tbl is None:
            return True
        return tbl.get(field_name, True)

    def get_ref_table_id(self, table_id: int, field_name: str) -> int:
        return self.fields_ref.get(table_id, {}).get(field_name, 0)

    def get_ref_field_id(self, table_id: int, field_name: str) -> int:
        if (table_id, field_name) in _KNOWN_COMPOSITE_RELATION_FIXES:
            return _KNOWN_COMPOSITE_RELATION_FIXES[(table_id, field_name)]
        return self.fields_ref_field.get(table_id, {}).get(field_name, 0)

    def get_field_def(self, table_id: int, field_name: str) -> FieldMeta | None:
        return self.fields_meta.get(table_id, {}).get(field_name)

    def get_field_defs_for_table(self, table_id: int) -> dict[str, FieldMeta]:
        return self.fields_meta.get(table_id, {})

    def get_key_field(self, table_id: int) -> str:
        return _KEY_FIELD.get(str(table_id), _KEY_FIELD["default"])

    def get_table_name(self, table_id: int) -> str:
        t = self.tables.get(table_id)
        return t.table_name if t else f"Table {table_id}"

    def get_tables_ordered(self) -> list[TablePlan]:
        return sorted(
            self.tables.values(),
            key=lambda t: (t.processing_order, t.table_id),
        )


def build_default_plan(package_code: str = "") -> ExecutionPlan:
    return ExecutionPlan(package_code=package_code, source="default")


def _build_field_meta(table_id: int, pf: dict, dynamic_opts: dict[int, list[str]] | None = None) -> FieldMeta | None:
    field_name = pf.get("fieldCaption", "") or pf.get("fieldInternalName", "")
    if not field_name:
        return None

    al_type    = str(pf.get("fieldType") or "").strip()
    py_type    = _AL_TYPE_MAP.get(al_type)
    max_length = int(pf.get("fieldLength") or 0)
    tid_str    = str(table_id)
    is_req     = field_name in _REQUIRED_FIELDS.get(tid_str, [])
    is_post_req= field_name in _POSTING_REQUIRED_FIELDS.get(tid_str, [])
    is_nz_req  = field_name in _NONZERO_REQUIRED_FIELDS.get(tid_str, [])
    # RÉVISÉ (31/08/2026) — demande Rami : "je veux que ça soit dynamique"
    # — _OPTION_VALUES (liste statique, découverte au coup par coup à
    # chaque nouvelle table rencontrée) n'est plus la source principale.
    # dynamic_opts (pré-récupéré via le nouvel endpoint AL /optionValues,
    # voir build_plan_from_bc) prime quand disponible ; repli sur la
    # liste statique uniquement si l'appel dynamique a échoué (extension
    # AL pas encore déployée sur cet environnement, erreur réseau...) —
    # aucune régression sur les tables déjà connues dans ce cas.
    field_id = int(pf.get("fieldId") or 0)
    opts = None
    if dynamic_opts is not None:
        opts = dynamic_opts.get(field_id)
    if opts is None:
        opts = _OPTION_VALUES.get(tid_str, {}).get(field_name, [])

    return FieldMeta(
        field_name=field_name,
        al_type=al_type,
        py_type=py_type,
        max_length=max_length,
        is_required=is_req,
        is_posting_required=is_post_req,
        is_nonzero_required=is_nz_req,
        option_values=opts,
    )


def build_plan_from_bc(
    tenant_id:    str,
    environment:  str,
    company_id:   str,
    package_code: str,
    token:        str,
) -> ExecutionPlan:
    from app.core.bc_api import get_package_tables_qc, get_package_fields_qc

    plan = ExecutionPlan(package_code=package_code, source="bc_api")

    try:
        pkg_tables = get_package_tables_qc(
            tenant_id, environment, company_id, package_code, token
        )
    except Exception:
        return build_default_plan(package_code)

    valid_tables = [pt for pt in pkg_tables if pt.get("tableId", 0)]
    for pt in valid_tables:
        tid = pt.get("tableId", 0)
        plan.tables[tid] = TablePlan(
            table_id         = tid,
            table_name       = pt.get("tableName", str(tid)),
            processing_order = int(pt.get("processingOrder", 1) or 1),
            skip_triggers    = bool(pt.get("skipTableTriggers", False)),
            delete_before    = bool(pt.get("deleteBeforeProcessing", False)),
        )

    # AJOUTÉ (07/08/2026) — PERFORMANCE : get_package_fields_qc était
    # appelée une fois par table, en séquence (7+ appels BC l'un après
    # l'autre pour un package Stock, avant même qu'Axe A/B démarrent —
    # gros contributeur à la lenteur du "chargement du prérequis"). Chaque
    # table est indépendante des autres : récupération en parallèle
    # (ThreadPoolExecutor), puis remplissage des dicts du plan en séquence
    # (rapide, pas de coût réseau) — comportement identique, juste la
    # collecte parallélisée.
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def _fetch_fields(tid: int):
        try:
            return tid, get_package_fields_qc(
                tenant_id, environment, company_id, package_code, tid, token
            ), None
        except Exception as exc:
            return tid, None, exc

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(_fetch_fields, pt.get("tableId", 0)) for pt in valid_tables]
        for fut in as_completed(futures):
            tid, pkg_fields, exc = fut.result()
            if exc is not None or pkg_fields is None:
                plan.fields[tid]           = {}
                plan.fields_ref[tid]       = {}
                plan.fields_ref_field[tid] = {}
                plan.fields_meta[tid]      = {}
                continue

            plan.fields[tid] = {
                pf.get("fieldCaption", ""): bool(pf.get("validateField", True))
                for pf in pkg_fields if pf.get("fieldCaption")
            }

            plan.fields_ref[tid] = {
                pf.get("fieldCaption", ""): int(pf.get("refTableId") or 0)
                for pf in pkg_fields if pf.get("fieldCaption")
            }

            plan.fields_ref_field[tid] = {
                pf.get("fieldCaption", ""): int(pf.get("refFieldId") or 0)
                for pf in pkg_fields if pf.get("fieldCaption")
            }

            meta_map: dict[str, FieldMeta] = {}
            # AJOUTÉ (31/08/2026) — pré-récupère dynamiquement les valeurs
            # Option de chaque champ Option de cette table (une fois par
            # champ, avant la boucle de construction), pour remplacer
            # _OPTION_VALUES par une vraie source live plutôt qu'une liste
            # découverte au coup par coup. Échec individuel d'un champ
            # (extension AL pas déployée, réseau...) : simplement absent
            # du dict, _build_field_meta bascule alors sur le repli
            # statique pour CE champ précis, sans bloquer les autres.
            from app.core.bc_api import get_option_values
            dyn_opts: dict[int, list[str]] = {}
            for pf in pkg_fields:
                if str(pf.get("fieldType") or "").strip() != "Option":
                    continue
                fno = int(pf.get("fieldId") or 0)
                if not fno:
                    continue
                try:
                    dyn_opts[fno] = get_option_values(
                        tenant_id, environment, company_id, tid, fno, token
                    )
                except Exception:
                    pass  # repli silencieux sur _OPTION_VALUES pour ce champ précis

            for pf in pkg_fields:
                fm = _build_field_meta(tid, pf, dyn_opts)
                if fm:
                    meta_map[fm.field_name] = fm
            plan.fields_meta[tid] = meta_map

    return plan


def get_execution_plan(
    profile_code: str,
    company_id:   str,
    package_code: str,
) -> ExecutionPlan:
    if not package_code or not company_id:
        return build_default_plan(package_code)

    try:
        from app.db.profiles_db import get_profile_by_code
        from app.core.bc_api import get_access_token, auth_kwargs_from_profile

        profile = get_profile_by_code(profile_code)
        if not profile:
            return build_default_plan(package_code)

        tenant_id     = profile.get("bc_tenant_id",    "").strip()
        client_id     = profile.get("bc_client_id",    "").strip()
        client_secret = profile.get("bc_client_secret","").strip()
        environment   = profile.get("bc_environment",  "").strip()

        if not all([tenant_id, client_id, client_secret, environment]):
            return build_default_plan(package_code)

        token = get_access_token(tenant_id, client_id, client_secret, **auth_kwargs_from_profile(profile))
        return build_plan_from_bc(
            tenant_id, environment, company_id, package_code, token
        )

    except Exception:
        return build_default_plan(package_code)