#!/usr/bin/env python3
"""Interface graphique locale de l'agent de stage.

Lance un petit serveur sur ton ordinateur (http://127.0.0.1:8765) et ouvre la page dans ton navigateur.
Rien n'est envoyé à une entreprise depuis l'interface : elle prépare les lettres et ouvre ta messagerie,
c'est toi qui cliques sur « Envoyer ».
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import webbrowser
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import agent
import sources
from candidature import lien_mailto, maj_tableau, nom_entreprise, poste, preparer_dossier

ICI = Path(__file__).parent
PAGE = ICI / "interface.html"
PORT = int(os.getenv("STAGE_PORT", "8765"))
VERROU = threading.Lock()
STATUTS = ["À envoyer", "Envoyée", "Relancée", "Entretien", "Acceptée", "Refus", "Abandon"]


class Erreur(Exception):
    pass


# ------------------------------------------------------------------ lecture
def statuts_tableau() -> dict:
    """(entreprise, poste) -> {statut, date_envoi, relance} lus dans l'onglet Suivi."""
    from openpyxl import load_workbook
    res = {}
    try:
        ws = load_workbook(agent.XLSX, data_only=False)["Suivi"]
    except Exception:
        return res
    for r in range(2, ws.max_row + 1):
        ent = (ws.cell(row=r, column=3).value or "").strip()
        if not ent:
            continue
        env = ws.cell(row=r, column=14).value
        info = {"statut": ws.cell(row=r, column=13).value or "",
                "date_envoi": env.strftime("%d/%m/%Y") if hasattr(env, "strftime") else (env or "")}
        if hasattr(env, "toordinal"):
            d = env.date() if hasattr(env, "date") else env
            info["relance"] = date.fromordinal(d.toordinal() + 7).strftime("%d/%m/%Y")
        res[(ent.lower(), (ws.cell(row=r, column=5).value or "").strip().lower())] = info
        res.setdefault((ent.lower(), ""), info)
    return res


def dossier_de(l: dict) -> Path | None:
    d = (l.get("decision") or {}).get("dossier")
    return Path(d) if d and Path(d).exists() else None


def etat() -> dict:
    profil, cache = agent.charger_profil(), agent.charger_cache()
    st = statuts_tableau()
    ordre = agent.classement(cache, profil, tout=True)
    prio = [e.lower() for e in profil.get("entreprises_prioritaires", [])]
    offres = []
    for l in ordre:
        o, a = l["offre"], l["analyse"]
        ent, pos = nom_entreprise(o, a), poste(o, a)
        suivi = st.get((ent.lower(), pos.lower())) or st.get((ent.lower(), "")) or {}
        dec = l.get("decision") or {}
        offres.append({
            "id": o["id"], "entreprise": ent, "poste": pos,
            "ville": a.get("ville") or o.get("ville", ""), "zone": a.get("zone", ""),
            "score": int(a.get("score", 0)), "verdict": a.get("verdict", ""), "moteur": a.get("moteur", ""),
            "duree": a.get("duree", ""), "niveau": a.get("niveau_requis", ""), "technos": a.get("technos") or [],
            "besoin": a.get("besoin_reel", ""), "notes": o.get("notes", ""), "raisons": a.get("raisons", []),
            "questions": a.get("questions_a_poser") or [], "url": o.get("url", ""), "source": o.get("source", ""),
            "decision": dec.get("choix", ""), "statut": suivi.get("statut", ""),
            "date_envoi": suivi.get("date_envoi", ""), "relance": suivi.get("relance", ""),
            "dossier_pret": dossier_de(l) is not None, "email_dest": dec.get("email_dest", ""),
            "prioritaire": any(e in ent.lower() for e in prio),
        })
    from candidature import date_debut
    titre = f"Stage {(profil.get('formation') or {}).get('diplome', '')}".strip()
    return {"offres": offres, "statuts": STATUTS, "seuil": profil["tri"]["score_minimum_shortlist"],
            "titre": titre, "sous_titre": date_debut(profil.get("stage") or {}),
            "moteur": "IA (Claude)" if os.getenv("ANTHROPIC_API_KEY") else "Règles locales",
            "tableau": str(agent.XLSX.name)}


# ------------------------------------------------------------------ actions
def _ligne(cache: dict, oid: str) -> dict:
    if oid not in cache:
        raise Erreur("Offre introuvable : recharge la page.")
    return cache[oid]


def _sauver_tableau(*args, **kw) -> int:
    try:
        return maj_tableau(*args, interactif=False, **kw)
    except PermissionError:
        raise Erreur("Le tableau Excel est ouvert : ferme-le puis réessaie.")


def act_chercher(_: dict) -> dict:
    profil, cache = agent.charger_profil(), agent.charger_cache()
    n = agent.analyser_nouvelles(agent.collecter(profil), profil, cache)
    return {"message": f"{n} nouvelle(s) offre(s) analysée(s)." if n else "Aucune nouvelle offre trouvée."}


def act_ajouter(d: dict) -> dict:
    profil, cache = agent.charger_profil(), agent.charger_cache()
    lien, texte = (d.get("lien") or "").strip(), (d.get("texte") or "").strip()
    if lien.startswith("http"):
        o = sources.depuis_url(lien)
    elif texte:
        o = sources.depuis_texte(texte, "collée")
    else:
        raise Erreur("Colle un lien (https://…) ou le texte de l'offre.")
    cache.pop(o["id"], None)
    agent.analyser_nouvelles([o], profil, cache)
    a = cache[o["id"]]["analyse"]
    return {"id": o["id"], "message": f"Offre analysée : {a.get('score')}/100 ({a.get('verdict')})."}


def act_preparer(d: dict) -> dict:
    profil, cache = agent.charger_profil(), agent.charger_cache()
    l = _ligne(cache, d["id"])
    o, a = l["offre"], l["analyse"]
    dossier = preparer_dossier(o, a, profil, agent.DOSSIER_CANDID)
    ligne = _sauver_tableau(agent.XLSX, o, a, "À envoyer", f"Dossier prêt : {dossier.relative_to(ICI)}")
    l["decision"] = {"choix": "oui", "le": date.today().isoformat(), "dossier": str(dossier)}
    agent.sauver_cache(cache)
    return {"message": f"Lettre et e-mail prêts (ligne {ligne} du tableau). Rien n'a été envoyé."}


def act_decision(d: dict) -> dict:
    cache = agent.charger_cache()
    l = _ligne(cache, d["id"])
    choix = d.get("choix")
    if choix == "reset":
        l["decision"] = None
    elif choix in ("non", "plus_tard"):
        l["decision"] = {"choix": choix, "le": date.today().isoformat()}
    else:
        raise Erreur("Choix inconnu.")
    agent.sauver_cache(cache)
    return {"message": {"non": "Offre écartée.", "plus_tard": "Gardée pour plus tard.", "reset": "Décision annulée."}[choix]}


def act_statut(d: dict) -> dict:
    st = d.get("statut")
    if st not in STATUTS:
        raise Erreur("Statut inconnu.")
    cache = agent.charger_cache()
    l = _ligne(cache, d["id"])
    o, a = l["offre"], l["analyse"]
    deja = statuts_tableau().get((nom_entreprise(o, a).lower(), poste(o, a).lower()), {})
    envoi = date.today() if st == "Envoyée" and not deja.get("date_envoi") else None
    _sauver_tableau(agent.XLSX, o, a, st, date_envoi=envoi)
    if not l.get("decision") or l["decision"].get("choix") != "oui":
        l["decision"] = {**(l.get("decision") or {}), "choix": "oui", "le": date.today().isoformat()}
        agent.sauver_cache(cache)
    msg = f"Statut : {st}."
    if envoi:
        msg += " Relance conseillée dans 7 jours."
    return {"message": msg}


def act_documents(d: dict) -> dict:
    cache = agent.charger_cache()
    dossier = dossier_de(_ligne(cache, d["id"]))
    if not dossier:
        raise Erreur("Aucun dossier préparé pour cette offre.")
    lire = lambda n: (dossier / n).read_text(encoding="utf-8") if (dossier / n).exists() else ""
    return {"lettre": lire("lettre_motivation.md"), "email": lire("email.txt"), "dossier": str(dossier.relative_to(ICI))}


def act_enregistrer(d: dict) -> dict:
    cache = agent.charger_cache()
    l = _ligne(cache, d["id"])
    dossier = dossier_de(l)
    if not dossier:
        raise Erreur("Aucun dossier préparé pour cette offre.")
    if "lettre" in d:
        (dossier / "lettre_motivation.md").write_text(d["lettre"], encoding="utf-8")
    if "email" in d:
        (dossier / "email.txt").write_text(d["email"], encoding="utf-8")
    if d.get("email_dest") is not None:
        l["decision"]["email_dest"] = d["email_dest"].strip()
        agent.sauver_cache(cache)
    return {"message": "Modifications enregistrées."}


def act_mailto(d: dict) -> dict:
    dest = (d.get("dest") or "").strip()
    if "@" not in dest:
        raise Erreur("Indique l'adresse e-mail du recruteur.")
    act_enregistrer({"id": d["id"], "email_dest": dest, **({"email": d["email"]} if "email" in d else {})})
    dossier = dossier_de(agent.charger_cache()[d["id"]])
    return {"lien": lien_mailto(dest, dossier),
            "message": "Ta messagerie s'ouvre : joins ton CV, relis, puis envoie. Ensuite, passe le statut à « Envoyée »."}


def ouvrir(chemin: Path) -> None:
    if sys.platform.startswith("win"):
        os.startfile(str(chemin))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(chemin)])
    else:
        subprocess.Popen(["xdg-open", str(chemin)])


def act_ouvrir(d: dict) -> dict:
    quoi = d.get("quoi")
    if quoi == "tableau":
        cible = agent.XLSX
    elif quoi == "cv":
        cible = Path(os.getenv("CV_PDF", ICI / "CV.pdf"))
    elif quoi == "dossier":
        cible = dossier_de(_ligne(agent.charger_cache(), d.get("id", "")))
        if not cible:
            raise Erreur("Aucun dossier préparé pour cette offre.")
    else:
        raise Erreur("Rien à ouvrir.")
    if not cible.exists():
        raise Erreur(f"Fichier introuvable : {cible.name}")
    ouvrir(cible)
    return {"message": f"Ouverture de {cible.name}…"}


ACTIONS = {"chercher": act_chercher, "ajouter": act_ajouter, "preparer": act_preparer, "decision": act_decision,
           "statut": act_statut, "documents": act_documents, "enregistrer": act_enregistrer,
           "mailto": act_mailto, "ouvrir": act_ouvrir}


# ------------------------------------------------------------------ serveur
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def _repondre(self, code: int, corps: bytes, type_: str = "application/json; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("Content-Type", type_)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corps)

    def _json(self, code: int, obj: dict) -> None:
        self._repondre(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def do_GET(self):
        chemin = urlparse(self.path).path
        if chemin in ("/", "/index.html"):
            self._repondre(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif chemin == "/api/etat":
            with VERROU:
                self._json(200, etat())
        else:
            self._json(404, {"erreur": "Introuvable"})

    def do_POST(self):
        # Refuse les requêtes venant d'autres sites (seule la page locale peut agir)
        origine = self.headers.get("Origin", "")
        if origine and urlparse(origine).hostname not in ("127.0.0.1", "localhost"):
            return self._json(403, {"erreur": "Origine refusée"})
        nom = urlparse(self.path).path.removeprefix("/api/")
        if nom not in ACTIONS:
            return self._json(404, {"erreur": "Action inconnue"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            donnees = json.loads(self.rfile.read(n) or b"{}")
            with VERROU:
                res = ACTIONS[nom](donnees)
            self._json(200, res)
        except Erreur as e:
            self._json(400, {"erreur": str(e)})
        except Exception as e:  # erreur inattendue : on l'affiche dans la page
            self._json(500, {"erreur": f"{e.__class__.__name__} : {e}"})


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    agent.assurer_tableau()
    serveur = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://127.0.0.1:{PORT}/"
    print(f"Interface ouverte sur {url}")
    print("Laisse cette fenêtre ouverte pendant que tu l'utilises. Ferme-la pour arrêter.")
    if "--sans-navigateur" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
