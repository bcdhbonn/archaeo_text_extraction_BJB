"""Automated unit & integration tests for the consolidated archaeo_extract package."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from archaeo_extract.cli import build_parser
from archaeo_extract.extractors import get_extractor, list_profiles
from archaeo_extract.extractors.cva import finalize_cva_entry
from archaeo_extract.ocr_cleaner import clean_ocr_text, dehyphenate, reflow_paragraphs
from archaeo_extract.skos import (
    SkosVocabulary,
    clean_ort,
    expand_compound_phrases,
    extract_dating_prefix,
    stem_german_word,
)


class TestOcrCleaner(unittest.TestCase):
    def test_dehyphenate_and_ocr_fixes(self):
        raw = "In Jiilich wurden rbmische Bodenbrst. und Siedlungs-\nreste entdeckt."
        cleaned = clean_ocr_text(raw, strip_bjb_headers=False)
        self.assertIn("Jülich", cleaned)
        self.assertIn("römische", cleaned)
        self.assertIn("Bodenbruchstück", cleaned)
        self.assertIn("Siedlungsreste", cleaned)

    def test_reflow_preserves_page_markers(self):
        text = "--- SEITE 12 ---\nErste Zeile\nzweite Zeile.\n\n--- SEITE 13 ---\nText."
        out = reflow_paragraphs(text)
        self.assertIn("--- SEITE 12 ---", out)
        self.assertIn("Erste Zeile zweite Zeile.", out)
        self.assertIn("--- SEITE 13 ---", out)


class TestSkos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vocab = SkosVocabulary.load()

    def test_vocab_loaded(self):
        self.assertGreater(len(self.vocab.data["Datierung"]), 50)
        self.assertGreater(len(self.vocab.data["Befund"]), 50)
        self.assertGreater(len(self.vocab.data["Fund"]), 50)

    def test_dating_prefix_split(self):
        epoch, rem = extract_dating_prefix("römische Siedlungsstelle")
        self.assertEqual(epoch, "Römische Zeit")
        self.assertEqual(rem, "Siedlungsstelle")

    def test_compound_expansion(self):
        expanded = expand_compound_phrases("Ziegel- und Keramikbruchstücke")
        self.assertEqual(expanded, ["Ziegelbruchstücke", "Keramikbruchstücke"])

    def test_clean_ort(self):
        self.assertEqual(clean_ort("Jülich"), "Jülich")
        self.assertEqual(clean_ort("im"), "-")
        self.assertEqual(clean_ort("ich"), "-")

    def test_resolve_concept(self):
        label, mtype = self.vocab.resolve_concept("Drag. 37")
        self.assertEqual(mtype, "broader")
        self.assertIsNotNone(label)

        label2, mtype2 = self.vocab.resolve_concept("2. Hälfte 3. Jh.")
        self.assertIn(mtype2, ("direct", "broader"))
        self.assertIn("n. Chr.", label2)

        # Regression: v. Chr. must NOT become n. Chr.
        label_bc, _ = self.vocab.resolve_concept("5. Jh. v. Chr.")
        self.assertIn("v. Chr.", label_bc)
        self.assertNotIn("n. Chr.", label_bc)

        # Regression: Reibschüssel -> Reibschale, not generic Schüssel
        label_rs, _ = self.vocab.resolve_concept("TS-Reibschüssel")
        self.assertEqual(label_rs, "Reibschale")

    def test_no_false_substring_match_holzbau(self):
        # Regression: Holzbau must NOT be mangled to Holzwerkstatt
        res = self.vocab.normalize_items_list("Holzbau", self.vocab.befund_lookup)
        self.assertFalse(any("Holzwerkstatt" in x for x in res), f"Unexpected mapping: {res}")

    def test_postprocess_record(self):
        rec = {
            "ort": "Jülich",
            "kreis": "Düren",
            "massnahme_id": "1. (1161/187)",
            "datierung_roh": "Augustus",
            "datierung_norm": "römisch",
            "befunde_roh": "römische Wasserleitung",
            "befunde_norm": "römische Wasserleitung",
            "funde_roh": "Sesterz, RIC 12",
            "funde_norm": "Sesterz, ric",
        }
        out = self.vocab.postprocess_record(rec)
        self.assertIn("Augustus", out["datierung_norm"])
        self.assertIn("Wasserleitung", out["befunde_norm"])
        self.assertNotIn("ric", out["funde_norm"].lower())

    def test_stem_german(self):
        self.assertEqual(stem_german_word("Gruben"), "grub")


class TestProfilesAndCva(unittest.TestCase):
    def test_profile_registry(self):
        names = {p["name"] for p in list_profiles()}
        self.assertEqual(names, {"bjb", "cva"})
        self.assertEqual(get_extractor("cva").name, "cva")
        with self.assertRaises(ValueError):
            get_extractor("unknown")

    def test_finalize_cva_entry(self):
        raw_entry = {
            "seitenzahl": 17,
            "gattung": "Argivisch",
            "tafel": "TAFEL 1",
            "katalognr": "1",
            "beilage": "",
            "gefaessform": "Fragment einer Amphore",
            "content_blocks": [
                "18 Tafel 1\n2148 a. Aus Argos, Heraion.",
                "H 12,4 cm – Dm 8,2 cm\n– Wst 0,6 cm.",
                "Feiner brauner Ton. Dunkler Firnis.",
                "IS leicht verschmutzt.",
                "AS: Am Bruchrand Mäanderband. IS: Gefirnisst. Deckel: Strichgruppen.",
                "SG I – II (750–690)",
            ],
        }
        parsed = finalize_cva_entry(raw_entry)
        self.assertEqual(parsed["inv_nr"], "2148 a")
        self.assertIn("Argos", parsed["herkunft_fundort"])
        self.assertIn("Wst 0,6 cm", parsed["masse"])
        self.assertEqual(parsed["datierung_stufe"], "SG I–II")
        self.assertEqual(parsed["datierung_jahre"], "750–690 v. Chr.")
        self.assertEqual(parsed["erhaltung"], "IS leicht verschmutzt.")
        self.assertIn("Deckel:", parsed["dekor"])
        self.assertNotIn("18 Tafel 1", parsed["dekor"])

    def test_gazetteer_within_rhineland(self):
        from archaeo_extract.editor_builder import load_gazetteer
        gaz = load_gazetteer()
        self.assertGreater(len(gaz), 50)
        for key, entry in gaz.items():
            self.assertTrue(50.0 <= entry["lat"] <= 52.1, f"{key} lat out of Rhineland: {entry}")
            self.assertTrue(5.8 <= entry["lon"] <= 8.2, f"{key} lon out of Rhineland: {entry}")
        self.assertNotIn("bau", gaz)
        self.assertNotIn("plateau", gaz)

    def test_cva_pdf_integration_if_present(self):
        sample_pdf = ROOT / "docs" / "043832385.pdf"
        if not sample_pdf.is_file():
            self.skipTest("Sample CVA PDF not present locally")
        extractor = get_extractor("cva")
        res = extractor.extract(sample_pdf, start_page=17, end_page=25)
        self.assertGreaterEqual(len(res.records), 20)
        self.assertEqual(res.profile, "cva")

    def test_cli_parser(self):
        parser = build_parser()
        args = parser.parse_args(["extract", "sample.pdf", "--profile", "cva", "--start", "17", "--end", "25"])
        self.assertEqual(args.profile, "cva")
        self.assertEqual(args.start, 17)
        self.assertEqual(args.end, 25)

        geo_args = parser.parse_args(["georef", "cva_test_extracted.json", "--profile", "cva", "--jsonld", "out.jsonld"])
        self.assertEqual(geo_args.profile, "cva")
        self.assertEqual(geo_args.jsonld, "out.jsonld")


class TestProfilesGisChronology(unittest.TestCase):
    def test_declarative_json_profiles(self):
        from archaeo_extract.profiles import load_all_profiles
        profs = load_all_profiles()
        self.assertIn("bjb", profs)
        self.assertIn("cva", profs)
        self.assertIn("columns", profs["bjb"])
        self.assertIn("systemPrompt", profs["cva"])

    def test_chronology_spans(self):
        from archaeo_extract.chronology import parse_chronology_span
        self.assertEqual(parse_chronology_span("750–690 v. Chr."), (-750, -690))
        self.assertEqual(parse_chronology_span("2. Hälfte 3. Jh. n. Chr."), (250, 300))
        self.assertEqual(parse_chronology_span("5. Jh. v. Chr."), (-500, -400))
        self.assertEqual(parse_chronology_span("Augustus"), (-27, 14))

    def test_python_gis_engine(self):
        from archaeo_extract.gis import (
            gauss_krueger_to_wgs84,
            georeference_record,
            parse_relative_vector,
            tk25_to_wgs84,
        )
        lat, lon = gauss_krueger_to_wgs84(2577700, 5622400)
        self.assertAlmostEqual(lat, 50.732, places=2)
        self.assertAlmostEqual(lon, 7.101, places=2)

        tk = tk25_to_wgs84("TK 5208")
        self.assertAlmostEqual(tk["lat"], 50.75, places=2)
        self.assertEqual(tk["uncertainty_m"], 5500)

        vec = parse_relative_vector("ca. 1,2 km nordwestlich von Bergheim")
        self.assertEqual(vec, (1200.0, 315.0))

        bjb_geo = georeference_record({"ort": "Bergheim", "massnahme_id": "1.", "datierung_norm": "Römische Zeit"}, profile="bjb")
        self.assertEqual(bjb_geo["tier"], 1)
        self.assertIsNotNone(bjb_geo["etrs89_e"])
        self.assertEqual(bjb_geo["start_year"], -50)

        cva_geo = georeference_record({"herkunft_fundort": "Aus Argos, Heraion", "datierung_stufe": "SG II", "datierung_jahre": "730–700 v. Chr."}, profile="cva")
        self.assertEqual(cva_geo["tier"], 1)
        self.assertIn("pleiades.stoa.org", cva_geo["pleiades_uri"])
        self.assertEqual(cva_geo["provenance_type"], "findspot")
        self.assertEqual(cva_geo["start_year"], -730)

        cva_market = georeference_record({"herkunft_fundort": "Aus dem Athener Kunsthandel"}, profile="cva")
        self.assertEqual(cva_market["provenance_type"], "art_market")


class TestPrecisionRecallUpgrades(unittest.TestCase):
    def test_skos_compounds_abbrevs_and_topk(self):
        vocab = SkosVocabulary.load()
        self.assertEqual(vocab.resolve_concept("Buntmetallfibel")[0], "Fibel")
        self.assertEqual(vocab.resolve_concept("TS")[0], "Terra Sigillata")
        self.assertEqual(vocab.resolve_concept("Heizungsanlage")[0], "Hypokaustum")
        self.assertEqual(vocab.resolve_concept("Kalksteinmauer")[0], "Mauer")

        focused = vocab.retrieve_relevant_concepts("Römische Wasserleitung und Terra Sigillata aus der Zeit des Augustus", top_k_per_cat=25)
        self.assertLessEqual(len(focused["Fund"]), 25)
        self.assertTrue(any("Augustus" in c["term"] for c in focused["Datierung"]))

    def test_bjb_segmentation_and_grounding(self):
        from archaeo_extract.extractors.bjb import segment_bjb_reports, verify_evidence_grounding

        sample = (
            "Aachen, Kr. Aachen.\n1. Römische Grube mit Terra Sigillata.\n\n"
            "Bergheim, Erftkreis.\n1. Begehung ohne archäologischen Befund und keine datierenden Funde. "
            "Ein Fragment ist vergleichbar mit einem Stück aus Trier."
        )
        segs = segment_bjb_reports(sample)
        self.assertEqual(len(segs), 2)
        self.assertEqual(segs[0]["ort_hint"], "Aachen")
        self.assertEqual(segs[1]["ort_hint"], "Bergheim")

        # Negation + parallel comparison filter
        rec_neg = {
            "ort": "Trier",
            "befunde_norm": "Grube",
            "funde_norm": "Keramik",
            "evidence_quote": "Begehung ohne archäologischen Befund und keine datierenden Funde.",
            "confidence": "high",
        }
        checked = verify_evidence_grounding(rec_neg, segs[1]["text"])
        self.assertTrue(checked["evidence_grounded"])
        self.assertEqual(checked["befunde_norm"], "-")
        self.assertEqual(checked["funde_norm"], "-")
        self.assertEqual(checked["ort"], "-")

        # Ungrounded hallucination check
        rec_hall = {
            "ort": "Bergheim",
            "befunde_norm": "Schlackenhalde",
            "evidence_quote": "Riesige mittelalterliche Burganlage mit Burggraben.",
            "confidence": "high",
        }
        checked2 = verify_evidence_grounding(rec_hall, segs[1]["text"])
        self.assertFalse(checked2["evidence_grounded"])
        self.assertEqual(checked2["confidence"], "low")

    def test_eval_harness(self):
        from archaeo_extract.eval_harness import evaluate_predictions
        gold = [{"inv_nr": "1", "gattung": "Argivisch", "datierung_stufe": "SG II"}]
        pred = [{"inv_nr": "1", "gattung": "Argivisch", "datierung_stufe": "SG II"}]
        m = evaluate_predictions(gold, pred, fields=("gattung", "datierung_stufe"), key_field="inv_nr")
        self.assertEqual(m["__macro_f1__"]["f1"], 1.0)

    def test_spatial_knowledge_graph_offline(self):
        import tempfile
        from archaeo_extract.knowledge_graph import ArchaeoKnowledgeGraph, haversine_km

        self.assertAlmostEqual(haversine_km(50.9375, 6.9603, 50.7374, 7.0982), 24.28, delta=0.5)
        with tempfile.TemporaryDirectory() as tmp:
            kg = ArchaeoKnowledgeGraph(Path(tmp) / "test.db")
            kg.ingest_records(
                [{"ort": "Bergheim", "kreis": "Erftkreis", "massnahme_id": "1.", "datierung_norm": "Römische Zeit", "befunde_norm": "Grube"}],
                source_doc="test_bjb",
                profile="bjb",
            )
            kg.ingest_records(
                [{"herkunft_fundort": "Aus Argos, Heraion", "gattung": "Argivisch", "gefaessform": "Krater", "datierung_stufe": "SG II", "datierung_jahre": "730–700 v. Chr."}],
                source_doc="test_cva",
                profile="cva",
            )
            st = kg.stats()
            self.assertEqual(st["observations"], 2)

            # Verify NFDI4Objects RDF/Turtle export (CIDOC-CRM + CRMarchaeo + GeoSPARQL + PROV-O + HECTOR URIs)
            n4o_path = Path(tmp) / "test_n4o.ttl"
            n4o_stats = kg.export_n4o_rdf(n4o_path)
            self.assertEqual(n4o_stats["records"], 2)
            self.assertGreater(n4o_stats["triples"], 20)
            self.assertGreaterEqual(n4o_stats["hector_links"], 1)
            from rdflib import Graph
            rg = Graph()
            rg.parse(n4o_path, format="turtle")
            self.assertEqual(len(rg), n4o_stats["triples"])
            self.assertEqual(st["georeferenced"], 2)
            rows = kg.query_sql("SELECT * FROM observations WHERE profile='cva' AND ort LIKE '%Argos%' AND start_year < -700")
            self.assertEqual(len(rows), 1)
            with self.assertRaises(ValueError):
                kg.query_sql("DROP TABLE observations")

            from archaeo_extract.relations import build_deterministic_measure_graph
            g = build_deterministic_measure_graph({"ort": "Kempen", "massnahme": "Grab 8", "befunde": ["Brandgrab"], "funde": ["Terra nigra"], "datierung": ["2. Jh."]})
            self.assertGreaterEqual(len(g["nodes"]), 4)
            self.assertGreaterEqual(len(g["edges"]), 3)
            added = kg.ingest_measure_graph(g, source_doc="test_bjb", ort="Kempen", massnahme="Grab 8")
            self.assertGreaterEqual(added, 3)
            self.assertGreaterEqual(kg.stats()["relations"], 3)
            kg.close()

    def test_hierarchical_subcomplex_parser(self):
        from archaeo_extract.complexes import parse_measure_complexes
        from archaeo_extract.skos import detect_massnahme_art

        sample = (
            "Kempen, Kr. Viersen (2412/011) (Ni97/0264). Bei Straßenbauarbeiten entdeckte L. Schutt "
            "einige Brandgräber. Eine Dokumentation war nicht möglich. "
            "Grab 1: Fdnr. 1; St. 2. 1) Becher, 4 RS, 13 WS, 3 BS, Grießbewurf, Bdm. 4 cm; unverbrannt, Sekundärbeigabe. "
            "2) Schüssel, 8 RS, 12 WS, 1 BS; unverbrannt, urna(?). "
            "3) Knochenbrand, 941 g, vollkommene Verbrennung, 20-50 J.; schwache Tendenz männlich. - Erste Hälfte 2. Jh. "
            "Grab 5: Fdnr. 6; St. 7. 1) Teller, 4 RS, 2 WS, 2 BS, Terra sigillata, Drag. 18/31; verbrannt, Primärbeigabe. "
            "2) Knochenbrand, ca. 30 g, erwachsen; sehr schwache Tendenz männlich. - Zweite Hälfte 2. Jh. "
            "Drei Fundkomplexe sind mangels Knochenbrand nicht sicher als Gräber zu bestimmen: "
            "Fdnr. 10; St. 11. Oberteil einer Fußschale (Abb. 26), 7 RS, 14 WS, rauhw., tongr., oben mit Pechanstrich. - 3. Jh."
        )
        vocab = SkosVocabulary.load()
        self.assertEqual(detect_massnahme_art(sample), "Baubeobachtung")
        res = parse_measure_complexes(sample, vocab)
        self.assertEqual(res["total_graves"], 2)
        self.assertEqual(res["total_uncertain_complexes"], 1)
        self.assertEqual(res["aggregated_start_year"], 100)
        self.assertEqual(res["aggregated_end_year"], 300)
        self.assertEqual(len(res["subcomplexes"]), 3)
        g1 = res["subcomplexes"][0]
        self.assertEqual(g1["label"], "Grab 1")
        self.assertEqual(g1["stelle_nr"], "St. 2")
        self.assertEqual(g1["anthropology"]["weight_g"], 941)
        self.assertEqual(g1["anthropology"]["sex"], "tend. männlich")
        self.assertEqual(g1["items"][1]["role"], "Urne")
        self.assertTrue(g1["items"][1]["uncertain"])
        g5 = res["subcomplexes"][1]
        self.assertEqual(g5["items"][0]["typ"], "Drag. 18/31")
        self.assertEqual(g5["items"][0]["role"], "Primärbeigabe")
        fk10 = res["subcomplexes"][2]
        self.assertTrue(fk10["uncertain"])
        self.assertEqual(fk10["dating_norm"], "3. Jh. n. Chr.")

    def test_cva_iconography_and_vision_helpers(self):
        from archaeo_extract.cva_iconography import extract_cva_iconography, scan_cva_iconography_spans
        from archaeo_extract.cva_vision import normalize_detections

        sample = (
            "Fragment eines Kraters. AS: im Bildfeld zwei Pferde und ein Wasservogel, "
            "darüber Stufenmäander, Zickzackband und konzentrische Kreise mit schraffierten Dreiecken."
        )
        ico = extract_cva_iconography(sample)
        self.assertIn("Krater", ico["formen"])
        self.assertIn("Pferd", ico["figuren"])
        self.assertIn("Wasservogel", ico["figuren"])
        self.assertIn("Stufenmäander", ico["motive"])
        self.assertIn("Zickzack", ico["motive"])
        self.assertIn("Konzentrische Kreise", ico["motive"])
        spans = scan_cva_iconography_spans(sample)
        self.assertGreaterEqual(len(spans), 6)

        dets = normalize_detections([
            {"category": "figur", "label": "Pferd", "katalognr": "6", "box_2d": [100, 200, 300, 450]},
            {"category": "motiv", "label": "Invalid", "box_2d": [500, 500, 501, 501]},
        ])
        self.assertEqual(len(dets), 1)
        self.assertEqual(dets[0]["label"], "Pferd")

    def test_roman_epoch_slicer(self):
        from archaeo_extract.epoch_slicer import _is_post_roman_heading_line, _is_roman_heading_line, is_roman_segment, trim_text_to_roman_section

        for hdr in ("Römische Zeit", "Romische Zeit", "Rbmische Zeit", "Rd mis che Zeit", "R 6 mis ch e Zeit", "RÖMISCHE    ZEIT", "Römerzeit"):
            self.assertTrue(_is_roman_heading_line(hdr), f"Failed on {hdr}")
        self.assertFalse(_is_roman_heading_line("Römische Sammlung"))
        for end_hdr in ("Fränkische Zeit (Merowingerzeit)", "FRÄNKISCHE ZEIT", "Mittelalter und frühe Neuzeit"):
            self.assertTrue(_is_post_roman_heading_line(end_hdr), f"Failed on {end_hdr}")

        sample = (
            "Steinzeit\nAltes Steinbeil aus Bergheim.\n\n"
            "Römische Zeit\nAachen, Kr. Aachen. Römische Villa mit Terra sigillata Drag. 37.\n"
            "Line 3\nLine 4\nLine 5\nLine 6\nLine 7\nLine 8\nLine 9\nLine 10\nLine 11\nLine 12\n"
            "Fränkische Zeit\nMerowingisches Gräberfeld."
        )
        trimmed = trim_text_to_roman_section(sample)
        self.assertNotIn("Steinbeil", trimmed)
        self.assertIn("Terra sigillata", trimmed)
        self.assertNotIn("Merowingisches", trimmed)
        self.assertTrue(is_roman_segment("Römische Trümmerstelle mit Ziegelstempel"))
        self.assertFalse(is_roman_segment("Bandkeramische Grube mit Silexklinge"))

    def test_century_and_negation_and_1970s_ocr(self):
        from archaeo_extract.chronology import parse_chronology_span
        from archaeo_extract.editor_builder import _is_negated_span
        from archaeo_extract.ocr_cleaner import clean_ocr_text

        # #1: "2. und 3. Jahrhunderts n. Chr." -> (100, 300) and compositional Von-Bis spans
        self.assertEqual(parse_chronology_span("2. und 3. Jahrhunderts n. Chr."), (100, 300))
        self.assertEqual(parse_chronology_span("Mitte bis zweite Hälfte 2. Jahrh."), (140, 200))
        self.assertEqual(parse_chronology_span("Ende 1. bis Anfang 2. Jh."), (75, 125))
        self.assertEqual(parse_chronology_span("ausgehendes 2. bis 1. Hälfte 3. Jh."), (175, 250))
        self.assertEqual(parse_chronology_span("1. Drittel bis Mitte 3. Jh."), (200, 260))
        vocab = SkosVocabulary.load()
        lbl, _ = vocab.resolve_concept("2. und 3. Jahrhunderts n. Chr.")
        self.assertEqual(lbl, "2.–3. Jahrhundert n. Chr.")

        # #2: Trailing negation ("Ziegel oder Mauerreste wurden nicht beobachtet.")
        s = "Ziegel oder Mauerreste wurden nicht beobachtet."
        self.assertTrue(_is_negated_span(s, 0, 6))   # Ziegel
        self.assertTrue(_is_negated_span(s, 12, 22))  # Mauerreste
        s_pos = "Ziegel und Mauerreste wurden beobachtet."
        self.assertFalse(_is_negated_span(s_pos, 0, 6))

        # #5: 1970s BJB OCR restoration
        noisy = (
            "Bonn (TK 5208). I. Der vom Augustusring bstlich der Romerstra Ee zum Rhein fiihrende Fufiweg. "
            "Zwei Fragmente einer siidgallischen Bilderschiissel und Reliefschiissel des Tbpfers. "
            "Bruchstiick. Friihflavisch, etwa 70-80 n. Chr."
        )
        cleaned = clean_ocr_text(noisy)
        for expected in ("1. Der", "östlich", "Römerstraße", "führende", "Fußweg", "südgallischen", "Bilderschüssel", "Reliefschüssel", "Töpfers", "Bruchstück", "Frühflavisch"):
            self.assertIn(expected, cleaned)

    def test_three_sprint_panel_upgrades(self):
        from archaeo_extract.editor_builder import _is_negated_span
        from archaeo_extract.ocr_cleaner import clean_ocr_text
        from archaeo_extract.skos import expand_compound_phrases, normalize_massnahme_art

        # Sprint 1A: NFKC Unicode ligatures (ﬁ, ﬂ, ﬀ)
        lig = clean_ocr_text("Scharnierﬁbel, oberﬂächenfunde, oﬀenbar beim Pﬂügen gefunden.")
        self.assertIn("Scharnierfibel", lig)
        self.assertIn("oberflächenfunde", lig)
        self.assertIn("offenbar", lig)
        self.assertIn("Pflügen", lig)

        # Sprint 1B: 3-part u.-compound expansion & (Syn: ...) stripping
        exp = expand_compound_phrases("Pfosten-, Abfall- u. Maukegruben, Römische Kaiserzeit (Syn: Kaiserzeit, kaiserzeitlich)")
        self.assertIn("Pfostengruben", exp)
        self.assertIn("Abfallgruben", exp)
        self.assertIn("Maukegruben", exp)
        self.assertTrue(all("(Syn:" not in x for x in exp))

        # Sprint 1B: Controlled 6-value massnahme_art
        self.assertEqual(normalize_massnahme_art("Archäologische Baubegleitung"), "Baubeobachtung")
        self.assertEqual(normalize_massnahme_art("Feldbegehung"), "Begehung")
        self.assertEqual(normalize_massnahme_art("Geomagnetik"), "Prospektion")
        self.assertEqual(normalize_massnahme_art("", "Zu neuen Funden s. o. S. 251."), "Literaturverweis")
        self.assertEqual(normalize_massnahme_art("", "Auf der ersten Sohle des Tagebaues geborgen."), "Unklar")

        # Sprint 1B: SKOS postprocess guards (kelt. != Germanisch, Ofen stays Befund, no Römische Eisenzeit)
        vocab = SkosVocabulary.load()
        rec = vocab.postprocess_record({
            "ort": "Zülpich",
            "datierung_roh": "kelt. Münzen, röm.",
            "datierung_norm": "Germanisch (SKOS), Römische Eisenzeit (SKOS)",
            "befunde_roh": "Töpferofen",
            "befunde_norm": "Ofen (Vorrichtung) (SKOS)",
            "funde_roh": "Münzen",
            "funde_norm": "Münze (SKOS)",
        })
        self.assertNotIn("Germanisch", rec["datierung_norm"])
        self.assertNotIn("Römische Eisenzeit", rec["datierung_norm"])
        self.assertIn("Latènezeit", rec["datierung_norm"])
        self.assertIn("Ofen", rec["befunde_norm"])
        self.assertNotIn("Ofen", rec["funde_norm"])

        # Sprint 3: Present-tense & contrastive negations
        s1 = "Nadel u. Scharnierstift fehlen."
        self.assertTrue(_is_negated_span(s1, 0, 5))
        s2 = "Sie stammen eher aus Siedlungsgruben als aus Gräbern."
        self.assertFalse(_is_negated_span(s2, s2.index("Siedlungsgruben"), s2.index("Siedlungsgruben") + 15))
        self.assertTrue(_is_negated_span(s2, s2.index("Gräbern"), s2.index("Gräbern") + 7))
        s3 = "Die Straße konnte nicht belegt werden."
        self.assertTrue(_is_negated_span(s3, s3.index("Straße"), s3.index("Straße") + 6))

    def test_german_morphological_nlp_and_multi_dating(self) -> None:
        from archaeo_extract.chronology import parse_chronology_span
        from archaeo_extract.skos import SkosVocabulary, generate_german_umlaut_stems, german_morph_key

        # Automatic umlaut & dative-plural (-ern) normalization without grammatical altLabels
        self.assertEqual(german_morph_key("Wohnhäusern"), "wohnhaus")
        self.assertEqual(german_morph_key("Heiligtümern"), "heiligtum")
        self.assertIn("wohnhäus", generate_german_umlaut_stems("Wohnhaus"))
        self.assertIn("heiligtüm", generate_german_umlaut_stems("Heiligtum"))
        self.assertIn("töpf", generate_german_umlaut_stems("Topf"))

        vocab = SkosVocabulary.load()
        for inflected, expected in (
            ("Wohnhäusern", "Wohnhaus"),
            ("Heiligtums", "Heiligtum"),
            ("Heiligtümern", "Heiligtum"),
            ("Tempelbezirks", "Tempelbezirk"),
            ("Antentempeln", "Antentempel"),
            ("Münzfunde", "Münzfund"),
            ("Sandsteinquadern", "Sandsteinquader"),
        ):
            lbl, mtype = vocab.resolve_concept(inflected)
            self.assertEqual(lbl, expected, f"Failed for {inflected}")
            self.assertEqual(mtype, "direct", f"Expected direct for {inflected}")

        # Multi-dating clause splitting & merging
        self.assertEqual(
            parse_chronology_span("Ende des 1. Jahrh. n. Chr. und insbesondere im 2. und 3. Jahrh. n. Chr."),
            (75, 300),
        )

    def test_embedding_fallback_in_skos_resolve(self) -> None:
        from archaeo_extract.skos import SkosVocabulary

        class _MockLinker:
            def __init__(self) -> None:
                self.calls = 0

            def link(self, query: str, *, category: str | None = None, top_k: int = 1):
                self.calls += 1
                if "verhüttungsrückstände" in query.lower():
                    return [{"term": "Schlacke (Reststoff)", "category": "Fund", "dense_sim": 0.78}]
                return [{"term": "Keramik", "category": "Fund", "dense_sim": 0.55}]

        mock = _MockLinker()
        vocab = SkosVocabulary.load(use_embeddings=True, embedding_min_sim=0.76, embedding_linker=mock)
        # Above threshold -> resolves via embedding and caches result
        lbl, mtype = vocab.resolve_concept("Verhüttungsrückstände", category="Fund")
        self.assertEqual(lbl, "Schlacke (Reststoff)")
        self.assertEqual(mtype, "embedding")
        lbl2, mtype2 = vocab.resolve_concept("Verhüttungsrückstände", category="Fund")
        self.assertEqual((lbl2, mtype2), ("Schlacke (Reststoff)", "embedding"))
        self.assertEqual(mock.calls, 1)  # cached!
        # Below threshold -> returns none (prevents semantic drift)
        lbl3, mtype3 = vocab.resolve_concept("unbekanntes Phänomen", category="Fund")
        self.assertEqual((lbl3, mtype3), (None, "none"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
