"""Construit le tableau de suivi Excel des recherches de stage."""
import json
import sys
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

HERE = Path(__file__).parent
DATA = HERE / "data" / "offres_initiales.json"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "Suivi_stages.xlsx"

VERDICTS = ["Possible", "À vérifier", "À négocier", "Plan B", "Déjà envoyée", "Pas possible", "Pas possible (en l'état)"]
STATUTS = ["À envoyer", "Envoyée", "Relancée", "Entretien", "Refus", "Acceptée", "Abandon"]
VERDICT_RANK = {v: i for i, v in enumerate(VERDICTS)}

FONT = "Arial"
HEAD_FILL = PatternFill("solid", start_color="1F3864")
thin = Side(style="thin", color="BFBFBF")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)

COLS = [
    ("N°", 5), ("Zone (priorité)", 20), ("Entreprise", 28), ("Ville", 20), ("Poste", 38),
    ("Type", 11), ("Durée annoncée", 16), ("Niveau demandé", 18), ("Technos", 28),
    ("Rémunération", 22), ("Verdict", 14), ("Pourquoi", 55), ("Statut", 12),
    ("Date d'envoi", 12), ("Relance prévue", 13), ("Réponse / date", 16),
    ("Contact (nom, mail, tél.)", 26), ("Lien", 40), ("Notes", 30), ("≈ km de chez toi", 10), ("Priorité", 22),
]
EXTRA_ROWS = 60  # lignes vides pré-formatées pour les nouvelles pistes


def style_header(ws, row=1):
    for c in range(1, len(COLS) + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = Font(name=FONT, bold=True, color="FFFFFF", size=10)
        cell.fill = HEAD_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER


def main():
    offres = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else []
    offres.sort(key=lambda o: (o.get("priorite", "3"), o["zone"], VERDICT_RANK.get(o["verdict"], 99), o.get("distance_km", 999)))
    import geo
    from candidature import _profil_local, zone_tableau
    profil = _profil_local()
    zones_tab = [zone_tableau(z["nom"]) for z in geo.zones(profil)] + [zone_tableau("Plus loin")]

    wb = Workbook()
    ws = wb.active
    ws.title = "Suivi"
    for i, (name, width) in enumerate(COLS, start=1):
        ws.cell(row=1, column=i, value=name)
        ws.column_dimensions[get_column_letter(i)].width = width
    style_header(ws)
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = "D2"
    ws.column_dimensions["U"].width = 22

    last = len(offres) + 1 + EXTRA_ROWS
    for r in range(2, last + 1):
        idx = r - 2
        o = offres[idx] if idx < len(offres) else None
        ws.cell(row=r, column=1, value=f'=IF(C{r}="","",ROW()-1)')
        if o:
            vals = [o["zone"], o["entreprise"], o["ville"], o["poste"], o["type"], o["duree"],
                    o["niveau"], o["technos"], o["remuneration"], o["verdict"], o["raison"],
                    o.get("statut", "À envoyer")]
            for c, v in enumerate(vals, start=2):
                ws.cell(row=r, column=c, value=v)
            if o.get("priorite"):
                ws.cell(row=r, column=21, value=o["priorite"])
            if o.get("distance_km") is not None:
                ws.cell(row=r, column=20, value=o["distance_km"])
            if o.get("date_envoi"):
                ws.cell(row=r, column=14, value=date.fromisoformat(o["date_envoi"]))
            if o.get("lien"):
                cell = ws.cell(row=r, column=18, value=o["lien"])
                cell.hyperlink = o["lien"]
                cell.font = Font(name=FONT, size=9, color="0563C1", underline="single")
        ws.cell(row=r, column=15, value=f'=IF(N{r}="","",N{r}+7)')
        for c in range(1, len(COLS) + 1):
            cell = ws.cell(row=r, column=c)
            if c != 18 or not o:
                cell.font = Font(name=FONT, size=9)
            cell.alignment = Alignment(vertical="top", wrap_text=c in (3, 4, 5, 7, 8, 9, 10, 12, 19))
            cell.border = BORDER
        ws.cell(row=r, column=14).number_format = "DD/MM/YYYY"
        ws.cell(row=r, column=15).number_format = "DD/MM/YYYY"
        # colonnes à remplir par l'utilisateur : fond jaune pâle
        for c in (13, 14, 16, 17, 19):
            ws.cell(row=r, column=c).fill = PatternFill("solid", start_color="FFF9E5")

    rng_k = f"K2:K{last}"
    dv_v = DataValidation(type="list", formula1='"' + ",".join(VERDICTS) + '"', allow_blank=True)
    dv_s = DataValidation(type="list", formula1='"' + ",".join(STATUTS) + '"', allow_blank=True)
    dv_t = DataValidation(type="list", formula1='"Offre,Spontanée"', allow_blank=True)
    ws.add_data_validation(dv_v); dv_v.add(rng_k)
    ws.add_data_validation(dv_s); dv_s.add(f"M2:M{last}")
    ws.add_data_validation(dv_t); dv_t.add(f"F2:F{last}")

    colors = {"Possible": "C6EFCE", "À vérifier": "FFEB9C", "À négocier": "FCE4D6",
              "Plan B": "DDEBF7", "Déjà envoyée": "E2EFDA"}
    for v, col in colors.items():
        ws.conditional_formatting.add(rng_k, FormulaRule(formula=[f'$K2="{v}"'], fill=PatternFill("solid", start_color=col)))
    ws.conditional_formatting.add(rng_k, FormulaRule(formula=['LEFT($K2,12)="Pas possible"'], fill=PatternFill("solid", start_color="FFC7CE")))
    # relance en retard : date passée et statut toujours "Envoyée"
    ws.conditional_formatting.add(f"O2:O{last}", FormulaRule(
        formula=[f'AND($O2<>"",$O2<=TODAY(),$M2="Envoyée")'],
        fill=PatternFill("solid", start_color="FF9999"), font=Font(name=FONT, bold=True)))
    ws.conditional_formatting.add(f"U2:U{last}", FormulaRule(formula=['LEFT($U2,1)="1"'], fill=PatternFill("solid", start_color="FFD966"), font=Font(name=FONT, bold=True)))
    ws.conditional_formatting.add(f"C2:C{last}", FormulaRule(formula=['LEFT($U2,1)="1"'], font=Font(name=FONT, bold=True)))
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COLS))}{last}"

    # ---- Tableau de bord ----
    db = wb.create_sheet("Tableau de bord")
    db.column_dimensions["A"].width = 28
    for col in "BCDE":
        db.column_dimensions[col].width = 16
    db["A1"] = "Tableau de bord — recherche de stage"
    db["A1"].font = Font(name=FONT, bold=True, size=14)
    db["A2"] = "Se met à jour tout seul à partir de l'onglet Suivi."
    db["A2"].font = Font(name=FONT, italic=True, size=9, color="808080")

    def header(row, labels):
        for i, lab in enumerate(labels):
            c = db.cell(row=row, column=1 + i, value=lab)
            c.font = Font(name=FONT, bold=True, color="FFFFFF", size=10)
            c.fill = HEAD_FILL
            c.border = BORDER

    def line(row, label, formulas):
        db.cell(row=row, column=1, value=label).font = Font(name=FONT, size=10)
        for i, f in enumerate(formulas):
            c = db.cell(row=row, column=2 + i, value=f)
            c.font = Font(name=FONT, size=10)
            c.alignment = Alignment(horizontal="center")
        for i in range(1 + len(formulas)):
            db.cell(row=row, column=1 + i).border = BORDER

    S = f"Suivi!$K$2:$K${last}"
    T = f"Suivi!$M$2:$M${last}"
    Z = f"Suivi!$B$2:$B${last}"
    header(4, ["Verdict", "Nombre"])
    r = 5
    for v in ["Possible", "À vérifier", "À négocier", "Plan B", "Déjà envoyée"]:
        line(r, v, [f'=COUNTIF({S},"{v}")']); r += 1
    line(r, "Pas possible", [f'=COUNTIF({S},"Pas possible*")']); r += 1
    line(r, "Total pistes", [f"=SUM(B5:B{r-1})"])
    db.cell(row=r, column=1).font = Font(name=FONT, bold=True); r += 2

    header(r, ["Statut", "Nombre"]); r += 1
    s0 = r
    for s in STATUTS:
        line(r, s, [f'=COUNTIF({T},"{s}")']); r += 1
    line(r, "Taux de réponse positive", [f'=IFERROR((B{s0+3}+B{s0+5})/(SUM(B{s0+1}:B{s0+5})),0)'])
    db.cell(row=r, column=2).number_format = "0%"
    r += 1
    line(r, "Relances en retard", [f'=SUMPRODUCT((Suivi!$O$2:$O${last}<>"")*(Suivi!$M$2:$M${last}="Envoyée")*(Suivi!$O$2:$O${last}<=TODAY()))'])
    r += 2

    header(r, ["Zone", "Pistes", "Possibles", "Envoyées"]); r += 1
    for z in zones_tab:
        line(r, z, [f'=COUNTIF({Z},"{z}")', f'=COUNTIFS({Z},"{z}",{S},"Possible")',
                    f'=COUNTIFS({Z},"{z}",{T},"<>À envoyer",{T},"<>")']); r += 1

    # ---- Mode d'emploi ----
    lg = wb.create_sheet("Mode d'emploi")
    lg.column_dimensions["A"].width = 24
    lg.column_dimensions["B"].width = 95
    rows = [
        ("Mode d'emploi", ""),
        ("Colonnes à remplir", "Les cellules en jaune pâle (Statut, Date d'envoi, Réponse, Contact, Notes) sont à remplir. La colonne Relance prévue se calcule seule (envoi + 7 jours) et devient rouge quand il faut relancer."),
        ("Ajouter une piste", "Remplir une ligne vide sous les pistes existantes. Le N° et la relance se calculent seuls. Exemple : Entreprise « Société X », Verdict « Possible », Statut « Envoyée », Date d'envoi « 12/11/2026 »."),
        ("Verdicts", "Possible = durée et niveau compatibles. À vérifier = infos manquantes (durée, date, offre encore active ?). À négocier = un critère bloque (souvent la durée), à proposer sur ta durée. Plan B = hors de ton domaine principal. Pas possible = niveau trop élevé ou durée non négociable."),
        ("Ta période de stage", f"{(profil.get('stage') or {}).get('duree_semaines_min', '?')} à {(profil.get('stage') or {}).get('duree_semaines_max', '?')} semaines, à partir du {(profil.get('stage') or {}).get('debut', '?')} (modifiable avec 0_configurer_profil.bat). Confirme les dates exactes auprès de ton établissement."),
        ("Gratification", "Obligatoire si le stage dépasse 2 mois (plus de 44 jours ou 308 heures de présence). Le minimum légal est revalorisé chaque 1er janvier (4,50 €/h en 2026) ; le taux retenu est celui en vigueur à la signature de la convention."),
        ("Zones", "La colonne Zone donne la priorité géographique : 1 = autour de ta ville, puis rayon élargi, puis tes autres villes, puis télétravail, puis « Plus loin ». La colonne « ≈ km de chez toi » donne la distance à vol d'oiseau."),
        ("Mise à jour automatique", "L'agent ajoute ses nouvelles offres triées dans cet onglet et passe le statut à « À envoyer » quand tu valides une candidature."),
        ("Attention", "Certaines annonces datent de plusieurs semaines : vérifie qu'elles sont toujours en ligne avant d'envoyer."),
    ]
    for i, (a, b) in enumerate(rows, start=1):
        ca, cb = lg.cell(row=i, column=1, value=a), lg.cell(row=i, column=2, value=b)
        ca.font = Font(name=FONT, bold=True, size=14 if i == 1 else 10)
        cb.font = Font(name=FONT, size=10)
        cb.alignment = Alignment(wrap_text=True, vertical="top")
        ca.alignment = Alignment(vertical="top")

    wb.save(OUT)
    print(f"OK {OUT} ({len(offres)} pistes)")


if __name__ == "__main__":
    main()
