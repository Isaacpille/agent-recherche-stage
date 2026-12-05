"""Tests de non-régression du tri des offres : python -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

import sources  # noqa: E402
from analyse import analyse_regles  # noqa: E402
from candidature import nettoyer_titre  # noqa: E402

PROFIL = yaml.safe_load((RACINE / "profil.exemple.yaml").read_text(encoding="utf-8"))
EXEMPLES = RACINE / "tests" / "exemples_offres"


def analyser(nom):
    o = sources.depuis_texte((EXEMPLES / nom).read_text(encoding="utf-8"), nom)
    o["coords"] = {"lat": PROFIL["recherche"]["ville"]["lat"], "lon": PROFIL["recherche"]["ville"]["lon"]}  # pas de réseau
    return analyse_regles(o, PROFIL)


class TestTri(unittest.TestCase):
    def test_bac5_fin_etudes_elimine(self):
        for nom in ("02_capgemini_bac5.txt", "07_sopra_ecole_inge.txt"):
            self.assertEqual(analyser(nom)["verdict"], "Pas possible", nom)

    def test_alternance_eliminee(self):
        self.assertEqual(analyser("03_alternance_calais.txt")["score"], 0)

    def test_offre_bac2_gardee(self):
        self.assertNotEqual(analyser("06_bpce_supervision_bac2.txt")["verdict"], "Pas possible")

    def test_jusqua_6_mois_pas_elimine(self):
        self.assertNotEqual(analyser("08_worldline_jusqua_6mois.txt")["verdict"], "Pas possible")

    def test_c_pas_confondu(self):
        technos = analyser("09_c_est_pas_du_c.txt")["technos"]
        self.assertNotIn("C", technos)
        self.assertIn("C++", technos)


class TestDoublons(unittest.TestCase):
    def test_meme_offre_relayee(self):
        a = sources.offre("Stage - Développeur/se Java - Lille", "Sopra Steria", "Lille", "x", url="u1")
        b = sources.offre("Stage : Développeur/se Java - Lille (F/H)", "Sopra-Steria", "Nord", "x", url="u2")
        c = sources.offre("Stage - Développeur/se Java - Lille", "Forums Talents Handicap", "Nord", "x", url="u3")
        self.assertEqual(len(sources.dedoublonner([a, b, c])), 1)


class TestTitres(unittest.TestCase):
    def test_nettoyage(self):
        self.assertEqual(nettoyer_titre("Stage : Stage – 3 mois – Développeur Python – Supervision F/H"),
                         "Développeur Python – Supervision")


if __name__ == "__main__":
    unittest.main()
