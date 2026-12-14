"""Unified SKOS vocabulary loader, JSON exporter, concept resolver, and record postprocessor.

Single source of truth replacing duplicated SKOS logic in:
- build_vocab_json.py
- Extraction_pipline_BJB.py
- build_standalone_editor.py
- generate_preview.py
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any

from rdflib import Graph, RDF, SKOS

from .config import get_vocab_json_path, get_vocab_ttl_path

SKOS_CATEGORY_ROOTS: dict[str, str] = {
    "http://vocabs.bcdh.uni-bonn.de/LVR_Fundansprachen/concept_4de8f3b0": "Datierung",
    "http://vocabs.bcdh.uni-bonn.de/LVR_Fundansprachen/concept_4c5049c7": "Befund",
    "http://vocabs.bcdh.uni-bonn.de/LVR_Fundansprachen/concept_e9dddde8": "Fund",
}

NUMISMATIC_STOPWORDS: set[str] = {
    "au", "ar", "s", "dp", "fol", "an", "d", "av", "rv", "ric", "ric²", "ric3", "ric4", "ric5",
    "av.", "rv.", "g", "mm", "ca", "v.", "chr.", "rom", "typ", "var", "nr.", "nr",
    "fund", "funde", "befund", "befunde", "datierung",
}

NON_ARCHAEO_BEFUNDE: set[str] = {
    "baugrube", "kabelgraben", "leitungsgraben", "ausschachtungsgrube", "baustelle", "acker", "begehung",
}

INVALID_ORTS: set[str] = {
    "ich", "im", "in", "am", "an", "der", "die", "das", "dem", "den", "und", "oder", "es",
    "wir", "sie", "er", "aus", "von", "bei", "jahresbericht", "aufgrabungen", "funde",
    "befunde", "römische zeit", "none", "null", "nan", "-", "",
}

EPOCH_ADJECTIVE_MAP: dict[str, str] = {
    "hallstattzeitlich": "Hallstattzeit",
    "latènezeitlich": "Latènezeit",
    "latenezeitlich": "Latènezeit",
    "spätlatènezeitlich": "Spätlatènezeit",
    "spätlatenezeitlich": "Spätlatènezeit",
    "frühlatènezeitlich": "Frühlatènezeit",
    "frühlatenezeitlich": "Frühlatènezeit",
    "merowingerzeitlich": "Merowingerzeit",
    "karolingerzeitlich": "Karolingerzeit",
    "völkerwanderungszeitlich": "Völkerwanderungszeit",
    "bronzezeitlich": "Bronzezeit",
    "eisenzeitlich": "Eisenzeit",
    "neolithisch": "Neolithikum",
    "mesolithisch": "Mesolithikum",
    "paläolithisch": "Paläolithikum",
    "bandkeramisch": "Bandkeramik",
    "schnurkeramisch": "Schnurkeramik",
    "römisch": "Römische Zeit",
    "spätrömisch": "Spätrömische Zeit",
    "frührömisch": "Frührömische Zeit",
    "kaiserzeitlich": "Römische Kaiserzeit",
    "mittelalterlich": "Mittelalter",
    "frühmittelalterlich": "Frühmittelalter",
    "hochmittelalterlich": "Hochmittelalter",
    "spätmittelalterlich": "Spätmittelalter",
    "ottonisch": "Ottonenzeit",
    "karolingisch": "Karolingerzeit",
    "merowingisch": "Merowingerzeit",
}

ROMAN_EMPERORS_DICT: dict[str, str] = {
    "augustus": "Augustus", "tiberius": "Tiberius", "caligula": "Caligula",
    "claudius": "Claudius", "claudius i": "Claudius I.", "vespasian": "Vespasian",
    "titus": "Titus", "domitian": "Domitian", "nerva": "Nerva", "trajan": "Trajan",
    "hadrian": "Hadrian", "antoninus pius": "Antoninus Pius", "marc aurel": "Marc Aurel",
    "lucius verus": "Lucius Verus", "commodus": "Commodus",
    "septimius severus": "Septimius Severus", "caracalla": "Caracalla", "geta": "Geta",
    "elagabal": "Elagabal", "severus alexander": "Severus Alexander",
    "julia maesa": "Julia Maesa", "gordian iii": "Gordian III.", "gordian iii.": "Gordian III.",
    "philippus i": "Philippus I.", "philippus i.": "Philippus I.", "decius": "Decius",
    "valerian": "Valerian", "gallienus": "Gallienus", "probus": "Probus",
    "diokletian": "Diokletian", "maxentius": "Maxentius",
    "constantin i": "Constantin I.", "constantin i.": "Constantin I.",
    "constantin ii": "Constantin II.", "constantin ii.": "Constantin II.",
    "constantius": "Constantius", "crispina": "Crispina", "lucilla": "Lucilla",
}

COMPOUND_SUFFIX_MAP: dict[str, str] = {
    "krug": "Krug (Gefäß)", "krüge": "Krug (Gefäß)",
    "einhenkelkrug": "Krug (Gefäß)", "zweihenkelkrug": "Krug (Gefäß)", "zweihenkelkrüge": "Krug (Gefäß)",
    "gefäß": "Gefäß (Behälter)", "gefäße": "Gefäß (Behälter)",
    "becher": "Becher", "teller": "Teller (Essgeschirr)",
    "topf": "Topf (Behälter)", "töpfe": "Topf (Behälter)",
    "reibschüssel": "Reibschale", "reibschüsseln": "Reibschale",
    "schüssel": "Schüssel (Gefäß)", "schüsseln": "Schüssel (Gefäß)",
    "schale": "Schale (Gefäß)", "schalen": "Schale (Gefäß)",
    "urne": "Aschenurne", "urnen": "Aschenurne",
    "amphore": "Amphore", "amphoren": "Amphore", "dolium": "Dolium",
    "fibel": "Fibel", "fibeln": "Fibel",
    "münze": "Münze (Tauschmittel)", "münzen": "Münze (Tauschmittel)",
    "ziegel": "Ziegel", "dachziegel": "Dachziegel", "dachziegelfragment": "Dachziegel",
    "mauer": "Mauer", "grube": "Grube", "graben": "Graben", "brunnen": "Brunnen",
    "as": "Münze (Tauschmittel)", "nemausus-as": "Münze (Tauschmittel)",
}

# Archaeological domain abbreviations & semantic synonyms -> SKOS preferred labels
ARCHAEO_ABBREV_SYNONYMS: dict[str, tuple[str, str]] = {
    "ts": ("Terra Sigillata", "Fund"),
    "ts-scherbe": ("Terra Sigillata", "Fund"),
    "ts-scherben": ("Terra Sigillata", "Fund"),
    "ts-teller": ("Terra Sigillata", "Fund"),
    "ts-schüssel": ("Terra Sigillata", "Fund"),
    "rs": ("Randscherbe", "Fund"),
    "ws": ("Wandscherbe", "Fund"),
    "bs": ("Bodenbruchstück", "Fund"),
    "fußbodenheizung": ("Hypokaustum", "Befund"),
    "heizungsanlage": ("Hypokaustum", "Befund"),
    "töpferabfall": ("Fehlbrand", "Fund"),
    "töpfereiabfall": ("Fehlbrand", "Fund"),
    "buntmetallfibel": ("Fibel", "Fund"),
    "bronzefibel": ("Fibel", "Fund"),
    "bronzemünze": ("Münze (Tauschmittel)", "Fund"),
    "silbermünze": ("Münze (Tauschmittel)", "Fund"),
    "goldmünze": ("Münze (Tauschmittel)", "Fund"),
    "hofheim": ("Römische Keramik", "Fund"),
    "almgren": ("Fibel", "Fund"),
}

# Global pattern scanner shared by editor builder & preview generator
GLOBAL_CONCEPT_PATTERNS: list[tuple[str, str, str]] = [
    # Roman Emperors & Rulers (Datierung)
    (r"Augustus", "datierung", "Augustus (SKOS)"),
    (r"Tiberius", "datierung", "Tiberius (SKOS)"),
    (r"Caligula", "datierung", "Caligula (SKOS)"),
    (r"Claudius I\.|Claudius", "datierung", "Claudius I. (SKOS)"),
    (r"Vespasian", "datierung", "Vespasian (SKOS)"),
    (r"Domitian", "datierung", "Domitian (SKOS)"),
    (r"Nerva", "datierung", "Nerva (SKOS)"),
    (r"Trajan", "datierung", "Trajan (SKOS)"),
    (r"Hadrian", "datierung", "Hadrian (SKOS)"),
    (r"Antoninus Pius", "datierung", "Antoninus Pius (SKOS)"),
    (r"Marc Aurel|Mark Aurel", "datierung", "Mark Aurel (SKOS)"),
    (r"Lucius Verus", "datierung", "Lucius Verus (SKOS)"),
    (r"Commodus", "datierung", "Commodus (SKOS)"),
    (r"Septimius Severus", "datierung", "Septimius Severus (SKOS)"),
    (r"Geta", "datierung", "Geta (SKOS)"),
    (r"Julia Maesa", "datierung", "Julia Maesa (SKOS)"),
    (r"Gordian III\.|Gordian III", "datierung", "Gordian III. (SKOS)"),
    (r"Philippus I\.|Philippus Arabs", "datierung", "Philippus Arabs (SKOS)"),
    (r"Constantin I\.|Konstantin I\.|Konstantin der Große", "datierung", "Konstantin der Große (SKOS)"),
    (r"Constantin II\.|Konstantin II\.", "datierung", "Konstantin II. (SKOS)"),
    (r"Crispina", "datierung", "Crispina (SKOS)"),
    (r"Lucilla", "datierung", "Lucilla (SKOS)"),
    # Archaeological Waterworks & Structures (Befund)
    (r"Eifelwasserleitung|römische\s+Wasserleitung|Wasserleitung", "befund", "Wasserleitung (SKOS)"),
    (r"Frischwasserkanäle|Kanal", "befund", "Kanal (Wasserbau) (SKOS)"),
    (r"Fundamentplatte|Fundament", "befund", "Fundament (SKOS)"),
    (r"Materialentnahmegrube|Materialentnahmest\.|Materialentnahme", "befund", "Materialentnahmegrube (SKOS)"),
    (r"Grubenhaus", "befund", "Grubenhaus (SKOS)"),
    (r"Bodenverfärbung(?:en)?|Verfärbung(?:en)?", "befund", "Bodenverfärbung (SKOS)"),
    (r"Kulturschicht(?:en)?|Brandschicht(?:en)?|Fundschicht(?:en)?|Planierschicht(?:en)?|Laufhorizont(?:e)?", "befund", "Kulturschicht (SKOS)"),
    (r"Pflasterung(?:en)?|Kiesstickung(?:en)?|Stickung(?:en)?|Steinsetzung(?:en)?|Quarzitbelag|Belag", "befund", "Pflaster (SKOS)"),
    (r"Mauerwerk|Mauerrest(?:befunde?|e)?|Mauerzug|Mauer(?:n)?", "befund", "Mauer (SKOS)"),
    (r"Pfostenlöcher|Pfostenloch|Pfostengruben(?:verfüllungen)?|Pfostengrube", "befund", "Pfostengrube (SKOS)"),
    (r"Pfostenbau(?:ten)?", "befund", "Pfostenbau (SKOS)"),
    (r"Kleinere\s+Gruben|Siedlungsgrube|Gruben(?:verfüllungen)?|Grube", "befund", "Grube (SKOS)"),
    (r"Brandgräberfeld(?:es|s)?|Brandgräber|Brandgrab", "befund", "Brandgrab (SKOS)"),
    (r"Gräberfeld(?:es|s)?|Bestattungsplatz(?:es|en|e|s)?", "befund", "Gräberfeld (SKOS)"),
    (r"Einzelgräber|Einzelgrab|Körpergräber|Körpergrab|Grab\s+\d+", "befund", "Grab (SKOS)"),
    (r"Siedlungsbefund|Siedlungsplatz|Siedlung(?:sreste)?|Streugehöften|Gehöft", "befund", "Siedlung (SKOS)"),
    (r"Villa rustica", "befund", "Villa rustica (SKOS)"),
    (r"Brunnenu\.|Brunnen", "befund", "Brunnen (SKOS)"),
    (r"Latrinenbefunden?|Latrine", "befund", "Latrine (SKOS)"),
    (r"Kleinfestung|Befestigung(?:sanlage)?|Handelsstation|Kastell|Lagervorstadt|Vorstadt", "befund", "Befestigung (SKOS)"),
    (r"Töpferei", "befund", "Töpferei (SKOS)"),
    (r"Vicus", "befund", "Vicus (SKOS)"),
    (r"Retentura|Legionslager", "befund", "Legionslager (SKOS)"),
    (r"Aquädukt", "befund", "Aquädukt (SKOS)"),
    (r"Befundstreuung", "befund", "Befundstreuung (SKOS)"),
    (r"röm\.\s+Straße|Straße|Via\s+Belgica|Fernstraße|Steinstraße", "befund", "Straße (SKOS)"),
    (r"Erdkeller", "befund", "Erdkeller (SKOS)"),
    (r"Holzpfosten|Pfosten(?:stellungen|setzungen)?", "befund", "Pfosten (SKOS)"),
    (r"Speicher", "befund", "Speicher (SKOS)"),
    (r"Feldbrandofen|Brennöfen|Brennofen|Töpferofen|Ofen", "befund", "Brennofen (SKOS)"),
    (r"Werkhütten", "befund", "Werkstatt (SKOS)"),
    (r"Werkplätze|Werkplatz", "befund", "Werkplatz (SKOS)"),
    (r"Grabenanlage|Straßengraben|Gräben|Graben", "befund", "Graben (SKOS)"),
    (r"Hohlweg", "befund", "Hohlweg (SKOS)"),
    (r"Erdwerk(?:es|s)?", "befund", "Erdwerk (SKOS)"),
    (r"Gebäude(?:s|n)?", "befund", "Gebäude (SKOS)"),
    (r"Materialentnahmebereiche", "befund", "Materialentnahmegrube (SKOS)"),
    (r"Schützengraben", "befund", "Schützengraben (SKOS)"),
    # Archaeological Vessels & Objects (Fund)
    (r"Einhenkelkrüge|Einhenkelkrug|Zweihenkelkrüge|Zweihenkelkrug|Krüge|Krug", "fund", "Krug (SKOS)"),
    (r"Weinamphore(?:n)?|Soßenamphore(?:n)?|Amphore(?:n)?", "fund", "Amphore (SKOS)"),
    (r"Dolium|Dolien", "fund", "Dolium (SKOS)"),
    (r"Halterner\s+Koch\s*topf|Kochtopf|Topf|Töpfe", "fund", "Topf (Behälter) (SKOS)"),
    (r"Haltern\s*\d+[a-z]?", "fund", "Römische Keramik (SKOS)"),
    (r"Schrägrandbecher|Glanztonware(?:becher)?|Firnisware|Becher", "fund", "Becher (SKOS)"),
    (r"rauhwandige\s+Ware|Scheibenware|feine\s+Ware", "fund", "Keramik (SKOS)"),
    (r"Terra\s+[Nn]igra", "fund", "Terra Nigra (SKOS)"),
    (r"Terra\s+[Rr]ubra", "fund", "Terra Rubra (SKOS)"),
    (r"Rädchen-?[Ss]igillata|Argonnen[Ss]igillata|Terra\s+[Ss]igillata|Sigillaten", "fund", "Terra Sigillata (SKOS)"),
    (r"Drag\.\s*\d+[a-z]?", "fund", "Terra Sigillata (SKOS)"),
    (r"Hofh(?:eim)?\.\s*\d+[a-z]?", "fund", "Römische Keramik (SKOS)"),
    (r"Fußschale(?:n)?|Schüssel(?:n)?", "fund", "Schüssel (Gefäß) (SKOS)"),
    (r"Schälchen|Schale(?:n)?", "fund", "Schale (SKOS)"),
    (r"Statuette(?:\s+des\s+Mars\s+Ultor)?", "fund", "Statuette (SKOS)"),
    (r"Helm", "fund", "Helm (SKOS)"),
    (r"Oberkörperpanzer|Lorica\s+segmentata|Panzerung", "fund", "Rüstung (SKOS)"),
    (r"Beinschienen|Beinschiene", "fund", "Rüstung (SKOS)"),
    (r"Armbrustspiralfibel|Emailscheibenfibel|Scheibenfibel|Fibel(?:n)?", "fund", "Fibel (SKOS)"),
    (r"Sesterzen|Sesterz", "fund", "Sesterz (SKOS)"),
    (r"Denare|Denar|Denarius", "fund", "Denarius (SKOS)"),
    (r"Dupondius|Dupondii", "fund", "Dupondius (SKOS)"),
    (r"Aureus|Aurei", "fund", "Aureus (SKOS)"),
    (r"Folles|Follis", "fund", "Folles (SKOS)"),
    (r"Münzen|Münze", "fund", "Münze (SKOS)"),
    (r"Niederbieber\s*\d+[a-z]?", "fund", "Niederbieber (SKOS)"),
    (r"Alze[iy]\s*\d+[a-z]?", "fund", "Alzei (SKOS)"),
    (r"Gose\s*\d+[a-z]?", "fund", "Gose (SKOS)"),
    (r"Arentsburg\s*\d+[a-z]?", "fund", "Arentsburg (SKOS)"),
    (r"Holdeurn\s*\d+[a-z]?", "fund", "Holdeurn (SKOS)"),
    (r"Hofh(?:eim)?\.?\s*\d+[a-z]?", "fund", "Hofheim (SKOS)"),
    (r"Gellep\s*\d+[a-z]?", "fund", "Gellep (SKOS)"),
    (r"RSNB\s*\d+[a-z]?", "fund", "Römische Keramik (SKOS)"),
    (r"Hüttenlehm(?:fragmente|reste|brocken)?", "fund", "Hüttenlehm (SKOS)"),
    (r"Ziegel(?:fragmente|bruchstücke|schutt|reste)?", "fund", "Ziegel (SKOS)"),
    (r"Sandstein(?:bruchstücke|brocken|quader)?|Keilsteine?", "fund", "Stein (SKOS)"),
    (r"Holzreste?", "fund", "Holz (SKOS)"),
    (r"Keramik(?:scherben|funde|fragmente)?|Siedlungskeramik|Oberflächenfunde", "fund", "Keramik (SKOS)"),
    (r"Henkelbruchstücke?|Randbruchstücke?|Wandbruchstücke?|Bodenbruchstücke?|Eisenteile?|Primärbeigabe(?:n)?|Sekundärbeigabe(?:n)?", "fund", "Fund (SKOS)"),
    (r"Scherben?|Wandscherbe(?:n)?|Randscherbe(?:n)?|Bodenscherbe(?:n)?|Randstück(?:e)?|Bodenstück(?:e)?", "fund", "Scherbe (SKOS)"),
    # Century & Dating Expressions (Datierung)
    (r"Spätantike|spätantik(?:e|en|er|es|em)?", "datierung", "Spätantike (SKOS)"),
    (r"spätrömisch(?:e|en|er|es|em)?|spätröm\.", "datierung", "Spätrömische Zeit (SKOS)"),
    (r"frührömisch(?:e|en|er|es|em)?|frühröm\.", "datierung", "Frührömische Zeit (SKOS)"),
    (r"römerzeitlich(?:e|en|er|es|em)?|römisch(?:e|en|er|es|em)?\s+Zeit|römisch(?:e|en|er|es|em)?|römerzeitl\.|röm\.", "datierung", "Römische Zeit (SKOS)"),
    (r"spätbronzezeitlich(?:e|en|er|es)?|spätbronze-", "datierung", "Spätbronzezeit (SKOS)"),
    (r"späteisenzeitlich(?:e|en|er|es)?|späteisenzeitl\.?", "datierung", "Späteisenzeit (SKOS)"),
    (r"früheisenzeitlich(?:e|en|er|es)?|früheisenzeitl\.?", "datierung", "Frühe Eisenzeit (SKOS)"),
    (r"mittleren\s+Eisenzeit|mittlere\s+Eisenzeit", "datierung", "Mittlere Eisenzeit (SKOS)"),
    (r"frühe\s+Eisenzeit", "datierung", "Frühe Eisenzeit (SKOS)"),
    (r"neolithisch(?:e|en|er|es|em)?|neolith\.", "datierung", "Neolithikum (SKOS)"),
    (r"metallzeitlich(?:e|en|er|es)?|metallzeitl\.", "datierung", "Metallzeit (SKOS)"),
    (r"eisenzeitlich(?:e|en|er|es)?|eisenzeitl\.", "datierung", "Eisenzeit (SKOS)"),
    (r"Ha\s+C|Hallstatt\s+C", "datierung", "Hallstatt C (SKOS)"),
    (r"spätlat[eè]nezeitlich(?:e|en|er|es|em)?|Spätlat[eè]ne(?:zeit)?|Frühlat\.|Frühlat[eè]nezeit|frühlat[eè]nezeitl\.", "datierung", "Latènezeit (SKOS)"),
    (r"Urnenfelderkultur|urnenfelderzeitlich(?:e|en|er)?|urnenfelder-(?:\s*bis\s*)?", "datierung", "Urnenfelderzeit (SKOS)"),
    (r"jüngereisenzeitl\.|jüngereisenzeitlich(?:e|en|er)?", "datierung", "Jüngere Eisenzeit (SKOS)"),
    (r"früheneuzeitl\.|früheneuzeitlich(?:e|en|er)?|frühe\s+Neuzeit|frühen\s+Neuzeit|neuzeitlich(?:e|en|er)?", "datierung", "Frühe Neuzeit (SKOS)"),
    (r"mittelalterl\.|mittelalterlich(?:e|en|er|es)?", "datierung", "Mittelalter (SKOS)"),
    (r"bandkeram\.|bandkeramisch(?:e|en|er)?", "datierung", "Bandkeramik (SKOS)"),
    (r"(?:(?:erste[ns]?|zweite[ns]?|dritte[ns]?|vierte[ns]?|letzte[ns]?|\d+\.)\s*(?:Hälfte|Drittel|Viertel)|Anfang|Mitte|Ende|ausgehend(?:e[nsr]?|es)?|früh(?:e[nsr]?|es)?|spät(?:e[nsr]?|es)?)(?:\s+(?:des\s+)?\d+\.)?\s+bis\s+(?:(?:erste[ns]?|zweite[ns]?|dritte[ns]?|vierte[ns]?|letzte[ns]?|\d+\.)\s*(?:Hälfte|Drittel|Viertel)|Anfang|Mitte|Ende|ausgehend(?:e[nsr]?|es)?|früh(?:e[nsr]?|es)?|spät(?:e[nsr]?|es)?)\s+(?:des\s+)?(?:\d+|l)[.-]\s*(?:Jahrh\.|Jahrhundert[es]?|Jhs?\.|Jh\.)(?:\s*[nv]\.\s*Chr\.)?", "datierung", "Datierung"),
    (r"(?:erste|zweite|zweiten|Anfang|Mitte|Ende)?\s*(?:Hälfte|Drittel|Viertel)?\s*(?:des\s+)?(?:\d+|l)[.-]\s*(?:und|u\.|bis|[-–/])\s*\d+\.\s*(?:Jahrh\.|Jahrhundert[es]?|Jhs?\.|Jh\.)(?:\s*[nv]\.\s*Chr\.)?", "datierung", "Datierung"),
    (r"(?:erste|zweite|zweiten|Anfang|Mitte|Ende)?\s*(?:Hälfte|Drittel|Viertel)?\s*(?:des\s+)?(?:\d+|l)[.-]\s*(?:Jahrh\.|Jahrhundert[es]?|Jhs?\.|Jh\.)(?:\s*[nv]\.\s*Chr\.)?", "datierung", "Datierung"),
    (r"\d+\.\s*[-–/]\s*\d+\.\s*(?:Jahrh\.|Jahrhundert[es]?|Jhs?\.|Jh\.)(?:\s*[nv]\.\s*Chr\.)?", "datierung", "Datierung"),
    (r"\d+\.\s*(?:Jahrh\.|Jahrhundert[es]?|Jhs?\.|Jh\.)(?:\s*[nv]\.\s*Chr\.)?", "datierung", "Datierung"),
    (r"(?:etwa|um|ca\.?)?\s*\d{1,4}\s*[-–]\s*\d{1,4}\s*[nv]\.\s*Chr\.?", "datierung", "Datierung"),
    (r"(?:(?:früh|spät)-?)?flavisch(?:e|en|er|es|em)?(?:\s+Zeit)?|augusteisch-tiberisch(?:e|en|er|es|em)?(?:\s+Zeit)?|Niederbieberhorizont|trajanisch(?:e|en|er|es)?(?:\s+Zeit)?|hadrianisch(?:e|en|er|es)?(?:\s+Zeit)?|antoninisch(?:e|en|er|es)?(?:\s+Zeit)?|severisch(?:e|en|er|es)?(?:\s+Zeit)?", "datierung", "Datierung"),
    (r"La\s+[Tt][eè]ne\s*[A-D](?:\s*/\s*[A-D])?", "datierung", "Latène C/D (SKOS)"),
    (r"mittlere[rn]?\s+Kaiserzeit|spätere\s+Kaiserzeit|kaiserzeitlich(?:e|en|er|es)?|kaiserzeitl\.?|Kaiserzeit", "datierung", "Römische Kaiserzeit (SKOS)"),
    # 90s/2000s LVR Activity / Measure Numbers (incl. "(PR2008/3019 u. 3020)", "(nW2008/0342)", "(0387/010)")
    (r"\(\s*(?:[A-Za-z]{1,3}\s*\d{2,4}/\d{3,4}(?:\s*(?:u\.|und|,|[-–])\s*\d{3,4})*|\d{3,4}/\d{3,4}(?:\s*(?:u\.|und|,|[-–])\s*\d{3,4})*)\s*\)|\b[A-Za-z]{2,3}\d{2,4}/\d{3,4}\b|\b\d{4}/\d{3,4}(?:,\s*\d{3,4})*\b", "aktivitaet", "Maßnahme (SKOS)"),
]


def parse_skos_ttl(ttl_path: str | Path) -> dict[str, list[dict[str, Any]]]:
    """Parse arch_vocab_rhineland.ttl into structured category lists."""
    data: dict[str, list[dict[str, Any]]] = {"Datierung": [], "Befund": [], "Fund": []}
    path = Path(ttl_path)
    if not path.is_file():
        return data

    g = Graph()
    g.parse(str(path), format="turtle")

    memo: dict[str, str | None] = {}

    def get_category(concept: Any, visited: set[Any] | None = None) -> str | None:
        c_str = str(concept)
        if c_str in memo:
            return memo[c_str]
        if visited is None:
            visited = set()
        if concept in visited:
            return None
        visited.add(concept)

        if c_str in SKOS_CATEGORY_ROOTS:
            return SKOS_CATEGORY_ROOTS[c_str]
        for broader in g.objects(concept, SKOS.broader):
            cat = get_category(broader, visited)
            if cat:
                memo[c_str] = cat
                return cat
        memo[c_str] = None
        return None

    seen_terms: dict[str, set[str]] = {"Datierung": set(), "Befund": set(), "Fund": set()}

    for concept in g.subjects(RDF.type, SKOS.Concept):
        cat_name = get_category(concept)
        if not cat_name:
            continue

        pref_labels = [
            str(label).strip()
            for label in g.objects(concept, SKOS.prefLabel)
            if getattr(label, "language", None) in (None, "de", "nl") and str(label).strip()
        ]
        if not pref_labels:
            continue

        main_term = pref_labels[0]
        if main_term.lower() in seen_terms[cat_name]:
            continue
        seen_terms[cat_name].add(main_term.lower())

        alt_labels = [
            str(alt).strip()
            for alt in g.objects(concept, SKOS.altLabel)
            if getattr(alt, "language", None) in (None, "de", "nl")
            and str(alt).strip()
            and str(alt).strip().lower() != main_term.lower()
        ]
        data[cat_name].append({
            "term": main_term,
            "alt": alt_labels,
            "category": cat_name,
            "uri": str(concept),
        })

    return data


HECTOR_SKOSMOS_API = "https://vocabs.bcdh.uni-bonn.de/rest/v1/hector"
HECTOR_SKOSMOS_WEB = "https://vocabs.bcdh.uni-bonn.de/hector/de/"

# Official HECTOR archaeological facets mapped to (ArchaeoExtract category, root label, URI)
# (Excludes 3D technical documentation software concepts so DCC terms never pollute BJB/CVA extraction)
HECTOR_FACETS: tuple[tuple[str, str, str], ...] = (
    ("Datierung", "Epoche", "http://vocabs.bcdh.uni-bonn.de/hector_epochs/c_4a572b1e"),
    ("Datierung", "Chronologisches Raster", "http://vocabs.bcdh.uni-bonn.de/hector_epochs/c_ad7adc66"),
    ("Datierung", "Kulturen", "http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_7e6fc993"),
    ("Befund", "Archäologische Befunde & Bodendenkmäler", "http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/facet_archaeological_features"),
    ("Befund", "Architektur und Urbanistik", "http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_6012dfee"),
    ("Fund", "Behälter", "http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_32129e10"),
    ("Fund", "Realia", "http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_98867cf5"),
    ("Fund", "Beleuchtungsgerät", "http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_4910f4ea"),
    ("Fund", "Bildhauerei", "http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_7e334826"),
    ("Fund", "Material", "http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_b2501d30"),
    ("Fund", "Techniken, Stile & Warengruppen", "http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/facet_techniques_styles_wares"),
    ("Fund", "Ornament", "http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_25df5832"),
)


def fetch_hector_skosmos(
    base_url: str = HECTOR_SKOSMOS_API,
    *,
    lang: str = "de",
    include_alt_labels: bool = True,
    include_hierarchy: bool = True,
    timeout: int = 25,
) -> dict[str, list[dict[str, Any]]]:
    """Fetch the live official HECTOR SKOS vocabulary from the BCDH Skosmos REST API.

    Traverses all archaeological HECTOR facets in parallel (preserving full SKOS broader hierarchy paths),
    enriches skos:altLabel synonyms from the Skosmos alphabetical index, and returns the canonical
    {'Datierung': [...], 'Befund': [...], 'Fund': [...]} dictionary.
    """
    from concurrent.futures import ThreadPoolExecutor
    import urllib.parse
    import urllib.request

    api = base_url.rstrip("/")

    def _get_json(path: str) -> dict[str, Any]:
        req = urllib.request.Request(
            api + path,
            headers={"Accept": "application/json", "User-Agent": "ArchaeoExtract/0.3"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    data: dict[str, list[dict[str, Any]]] = {"Datierung": [], "Befund": [], "Fund": []}
    seen_terms: dict[str, set[str]] = {"Datierung": set(), "Befund": set(), "Fund": set()}
    items_by_uri: dict[str, list[dict[str, Any]]] = {}

    if include_hierarchy:
        # Parallel BFS via /children captures every concept AND its exact HECTOR broader hierarchy path!
        def _fetch_children(node: tuple[str, str, list[str]]) -> tuple[tuple[str, str, list[str]], list[dict[str, Any]]]:
            cat_name, uri, path = node
            try:
                q = urllib.parse.quote(uri, safe="")
                payload = _get_json(f"/children?uri={q}&lang={lang}")
                return node, list(payload.get("narrower") or [])
            except Exception:
                return node, []

        frontier: list[tuple[str, str, list[str]]] = [
            (cat, uri, [root_lbl]) for cat, root_lbl, uri in HECTOR_FACETS
        ]
        visited: set[tuple[str, str]] = {(cat, uri) for cat, _, uri in HECTOR_FACETS}

        with ThreadPoolExecutor(max_workers=12) as pool:
            while frontier:
                next_frontier: list[tuple[str, str, list[str]]] = []
                for (cat_name, _p_uri, path), kids in pool.map(_fetch_children, frontier):
                    for rec in kids:
                        term = str(rec.get("prefLabel") or "").strip()
                        uri = str(rec.get("uri") or "").strip()
                        if not term or not uri:
                            continue
                        low = term.lower()
                        if low not in seen_terms[cat_name]:
                            seen_terms[cat_name].add(low)
                            entry: dict[str, Any] = {
                                "term": term,
                                "alt": [],
                                "category": cat_name,
                                "uri": uri,
                                "path": path,
                            }
                            data[cat_name].append(entry)
                            items_by_uri.setdefault(uri, []).append(entry)
                        if rec.get("hasChildren") and (cat_name, uri) not in visited:
                            visited.add((cat_name, uri))
                            next_frontier.append((cat_name, uri, path + [term]))
                frontier = next_frontier
    else:
        def _fetch_facet(cat_lbl_uri: tuple[str, str, str]) -> tuple[str, list[dict[str, Any]]]:
            cat_name, _lbl, parent_uri = cat_lbl_uri
            q = urllib.parse.quote(parent_uri, safe="")
            payload = _get_json(f"/search?query=*&parent={q}&lang={lang}&unique=true")
            return cat_name, list(payload.get("results") or [])

        with ThreadPoolExecutor(max_workers=6) as pool:
            for cat_name, results in pool.map(_fetch_facet, HECTOR_FACETS):
                for rec in results:
                    term = str(rec.get("prefLabel") or "").strip()
                    uri = str(rec.get("uri") or "").strip()
                    if not term or not uri:
                        continue
                    low = term.lower()
                    if low in seen_terms[cat_name]:
                        continue
                    seen_terms[cat_name].add(low)
                    entry = {"term": term, "alt": [], "category": cat_name, "uri": uri, "path": []}
                    data[cat_name].append(entry)
                    items_by_uri.setdefault(uri, []).append(entry)

    # 2. Enrich altLabels from Skosmos alphabetical index (A-Z, 0-9)
    if include_alt_labels and items_by_uri:
        letters = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ") + ["0-9"]

        def _fetch_index(ch: str) -> list[dict[str, Any]]:
            try:
                payload = _get_json(f"/index/{urllib.parse.quote(ch)}?lang={lang}")
                return list(payload.get("indexConcepts") or [])
            except Exception:
                return []

        with ThreadPoolExecutor(max_workers=8) as pool:
            for entries in pool.map(_fetch_index, letters):
                for rec in entries:
                    alt = str(rec.get("altLabel") or "").strip()
                    uri = str(rec.get("uri") or "").strip()
                    if not alt or uri not in items_by_uri:
                        continue
                    for target in items_by_uri[uri]:
                        if alt.lower() != target["term"].lower() and alt not in target["alt"]:
                            target["alt"].append(alt)

    return data


def merge_local_extensions(
    data: dict[str, list[dict[str, Any]]],
    ext_ttl_path: str | Path | None = None,
) -> tuple[int, int]:
    """Merge curated local HECTOR extensions (.ttl) into vocab data (adding new concepts & altLabels)."""
    ext_path = Path(ext_ttl_path) if ext_ttl_path else (get_vocab_json_path().parent / "hector_local_extensions.ttl")
    if not ext_path.is_file():
        return 0, 0
    ttl = ext_path.read_text(encoding="utf-8")
    prefixes: dict[str, str] = {}
    for m in re.finditer(r"@prefix\s+([A-Za-z0-9_-]*):\s*<([^>]+)>\s*\.", ttl):
        prefixes[m.group(1)] = m.group(2)

    def _expand(tok: str) -> str:
        t = tok.strip()
        if t.startswith("<") and t.endswith(">"):
            return t[1:-1]
        if ":" in t:
            pre, loc = t.split(":", 1)
            if pre in prefixes:
                return prefixes[pre] + loc
        return t

    added_concepts = 0
    added_alts = 0
    for blk in re.split(r"\.\s*(?:\r?\n|$)", ttl):
        clean = re.sub(r"^\s*#.*$", "", blk, flags=re.MULTILINE).strip()
        if not clean or clean.startswith("@prefix") or clean.startswith("@base"):
            continue
        if "skos:prefLabel" not in clean:
            continue
        sm = re.match(r"^(\S+)\s+([\s\S]+)$", clean)
        if not sm:
            continue
        uri = _expand(sm.group(1))
        body = sm.group(2)
        pref_m = re.search(r'skos:prefLabel\s+"([^"]+)"', body)
        if not pref_m:
            continue
        pref = pref_m.group(1).strip()
        subj_m = re.search(r'dct:subject\s+"([^"]+)"', body)
        cat = subj_m.group(1).strip() if subj_m else "Fund"
        if cat not in ("Datierung", "Befund", "Fund"):
            cat = "Fund"
        alts: list[str] = []
        for am in re.finditer(r'skos:altLabel\s+([^\.;]+)', body):
            for lit in re.findall(r'"([^"]+)"', am.group(1)):
                if lit.strip() and lit.strip() not in alts:
                    alts.append(lit.strip())

        bucket = data.setdefault(cat, [])
        existing = next((it for it in bucket if str(it.get("term", "")).strip().lower() == pref.lower()), None)
        if existing is not None:
            cur_alts = list(existing.get("alt") or [])
            cur_low = {a.lower() for a in cur_alts}
            for a in alts:
                if a.lower() not in cur_low:
                    cur_alts.append(a)
                    cur_low.add(a.lower())
                    added_alts += 1
            existing["alt"] = cur_alts
        else:
            bucket.append({"term": pref, "uri": uri, "alt": alts, "path": f"{cat} › HECTOR-Erweiterung"})
            added_concepts += 1

    return added_concepts, added_alts


def build_vocab_json(
    ttl_path: str | Path | None = None,
    output_json: str | Path | None = None,
    *,
    from_hector: bool = True,
    hector_api_url: str = HECTOR_SKOSMOS_API,
) -> dict[str, list[dict[str, Any]]]:
    """Sync the official HECTOR SKOS vocabulary from Skosmos (default) or parse a local TTL file, and write vocabularies.json."""
    dst = Path(output_json) if output_json else get_vocab_json_path()
    if ttl_path or not from_hector:
        src = Path(ttl_path) if ttl_path else get_vocab_ttl_path()
        data = parse_skos_ttl(src)
    else:
        data = fetch_hector_skosmos(hector_api_url)
    merge_local_extensions(data)
    dst.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def stem_german_word(word: str) -> str:
    """Strip common German inflectional and plural suffixes (incl. dative plural -ern, never stripping semantic heads)."""
    w = word.lower().strip()
    for end in ("ern", "en", "er", "es", "em", "e", "n", "s"):
        if len(w) - len(end) >= 4 and w.endswith(end):
            return w[: -len(end)]
    return w


def german_morph_key(word: str) -> str:
    """Morphological normalizer for German nouns/adjectives: strips inflectional suffixes (incl. -ern)
    and folds umlauts (äu->au, ä->a, ö->o, ü->u) so 'Wohnhäusern' == 'Wohnhaus' and 'Heiligtümern' == 'Heiligtum'."""
    s = stem_german_word(word)
    # Fold German stem umlauts (longest diphthong 'äu' first)
    s = s.replace("äu", "au").replace("ä", "a").replace("ö", "o").replace("ü", "u")
    return s


def generate_german_umlaut_stems(lemma: str) -> list[str]:
    """Generate the regular German umlaut plural stem(s) for a single-word lemma (e.g. 'Wohnhaus' -> ['wohnhäus'],
    'Heiligtum' -> ['heiligtüm'], 'Topf' -> ['töpf'], 'Graben' -> ['gräben'], 'Ofen' -> ['öfen'])."""
    w = lemma.strip().lower()
    if not w or " " in w or len(w) < 4:
        return []
    out: list[str] = []
    # Match the last umlautable vowel/diphthong in the final syllable (including words ending in -en/-el/-er like Graben/Ofen/Hammer)
    base = w[:-2] if (len(w) >= 5 and w.endswith(("en", "el", "er"))) else w
    tail = w[len(base):]
    m = re.search(r"(au|[aou])([^aeiouäöüy]*)$", base)
    if m:
        v = m.group(1)
        uml = {"au": "äu", "a": "ä", "o": "ö", "u": "ü"}[v]
        umlauted = base[: m.start(1)] + uml + base[m.end(1) :] + tail
        if umlauted != w:
            out.append(umlauted)
            # Also add truncated stem when lemma ends in -en (e.g. "Ofen" -> "öfen" already, "Graben" -> "gräben")
    return out


def detect_massnahme_art(text: str) -> str:
    """Deterministically classify the archaeological measure type (Art der Maßnahme) from German report text."""
    if not text:
        return "Unbestimmt"
    low = text.lower()
    # Ignore BJB running headers ("Ausgrabungen, Funde und Befunde 1997") and negated phrases ("nicht untersucht")
    low = re.sub(r"\bausgrabungen,\s+funde\s+und\s+befunde\s+\d{4}\b", " ", low)
    low = re.sub(r"\bnicht\s+untersucht\w*\b", " ", low)
    rules = [
        ("Luftbildprospektion", r"\b(luftbild(?:er|ern|befund|prospektion)?|bewuchsmerkmal)\b"),
        ("Geophysik", r"\b(geomagnetik|geophysik\w*|georadar|magnetometer|widerstandsmessung)\b"),
        ("Sondage", r"\b(sondage\w*|suchschnitt\w*|probeschnitt\w*|schürf\w*)\b"),
        ("Rettungsgrabung", r"\b(rettungsgrabung\w*|notbergung\w*|notgrabung\w*)\b"),
        ("Baubeobachtung", r"\b(baugrube\w*|baustelle\w*|straßenbau\w*|bauarbeiten|erdarbeiten|ausschachtung\w*|kabelgraben|leitungsgraben|trasse\w*|abgeschoben\w*|bagger\w*|baubeobachtung\w*|bauüberwachung\w*|beobachtete\w*)\b"),
        ("Feldbegehung", r"\b(begehung\w*|feldbegehung\w*|prospektion\w*|lesefund\w*|oberflächenfund\w*|ackerbegehung\w*)\b"),
        ("Bohrung", r"\b(bohrung\w*|bohrkern\w*|rammkernsondierung)\b"),
        ("Ausgrabung", r"\b(ausgrabung\w*|grabung\w*|untersuchungsfläche\w*|freigelegt\w*|untersucht\w*|schnitt\s+von)\b"),
        ("Zufallsfund", r"\b(zufallsfund\w*|einzelfund\w*|beim\s+pflügen)\b"),
    ]
    for label, pat in rules:
        if re.search(pat, low):
            return label
    return "Fundmeldung"


def clean_ort(ort_val: Any) -> str:
    if not ort_val or not isinstance(ort_val, str):
        return "-"
    cleaned = ort_val.strip()
    if cleaned.lower() in INVALID_ORTS or len(cleaned) <= 1:
        return "-"
    if re.match(r"^(ich|im|in|an|am|der|die|das)\b", cleaned, re.IGNORECASE):
        return "-"
    return cleaned


def extract_dating_prefix(term: str) -> tuple[str | None, str]:
    """Split a leading epoch adjective (e.g., 'römische Siedlung') into (epoch, remainder)."""
    clean = re.sub(r"\s*\(skos\)", "", term, flags=re.IGNORECASE).strip()
    words = clean.split()
    if not words:
        return None, clean

    stemmed_adj = words[0].lower()
    for end in ("en", "er", "es", "em", "e", "n", "s"):
        if stemmed_adj.endswith(end) and len(stemmed_adj) - len(end) >= 5:
            stemmed_adj = stemmed_adj[: -len(end)]
            break

    epoch_name = None
    if stemmed_adj in EPOCH_ADJECTIVE_MAP:
        epoch_name = EPOCH_ADJECTIVE_MAP[stemmed_adj]
    elif stemmed_adj.endswith("zeitlich"):
        epoch_name = stemmed_adj[:-8].capitalize() + "zeit"

    if epoch_name:
        remainder = " ".join(words[1:]).strip() if len(words) > 1 else ""
        return epoch_name, remainder
    return None, clean


def normalize_massnahme_art(raw_art: str, context_text: str = "") -> str:
    """Normalize any free-text measure type into the controlled 6-value archaeological vocabulary:
    Ausgrabung | Baubeobachtung | Begehung | Prospektion | Zufallsfund | Literaturverweis
    """
    src = f"{raw_art or ''} {context_text[:280] if context_text else ''}".lower()
    raw_low = (raw_art or "").strip().lower()
    # Explicit pure literature cross-reference ("s. o. S. 251", "Zu ... vgl. H. Berkel, Arch. Rheinland 2008, 81-83")
    if any(k in raw_low for k in ("literatur", "verweis", "fundvorlage", "fund vorlage")):
        return "Literaturverweis"
    ctx_strip = (context_text or "").strip()
    if ctx_strip and len(ctx_strip) < 340 and re.search(
        r"\b(?:s\.\s*[ou]\.\s*S\.|siehe\s+[A-Z]|vgl\.\s+(?:oben|unten|Arch\.|Ausgr\.)|Zu[mr]?\s+[^.]{3,240}?\b(?:vgl\.|siehe|s\.\s*[ou]\.)|vgl\.[^.]{0,120}(?:Arch\.\s*Rheinland|Ausgr\.\s*im\s*Rheinland|Bonner\s*Jahrb\.))",
        ctx_strip,
        re.IGNORECASE,
    ):
        if not re.search(r"\b(?:fand(?:en)?\s+sich|kamen\s+zutage|Verbleib:|Suchschnitt|Grabungsfl)\b", ctx_strip, re.IGNORECASE):
            return "Literaturverweis"
    if any(k in raw_low for k in ("luftbild", "geophysik", "geomagnetik", "georadar", "prospektion", "bohrung", "sondage", "feldsondierung", "sondierung")):
        return "Prospektion"
    if any(k in raw_low for k in ("begehung", "feldbegehung", "flächenbegehung", "oberflächenfund", "lesefund", "aufsammlung")):
        return "Begehung"
    if any(k in raw_low for k in ("baubeobachtung", "baubegleitung", "bauüberwachung", "beobachtung", "bauausschachtung", "baumaßnahme", "sachverhaltsermittlung")):
        return "Baubeobachtung"
    if any(k in raw_low for k in ("ausgrabung", "grabung", "rettungsgrabung", "notgrabung", "notbergung", "forschungsgrabung", "testgrabung", "untersuchung")):
        return "Ausgrabung"
    if any(k in raw_low for k in ("zufallsfund", "einzelfund")):
        return "Zufallsfund"
    if any(k in raw_low for k in ("unklar", "unbestimmt", "unbekannt")):
        return "Unklar"
    # Fallback to context-based detection mapped to controlled 7-value vocabulary (never guess Zufallsfund!)
    det = detect_massnahme_art(src)
    map_7 = {
        "Luftbildprospektion": "Prospektion",
        "Geophysik": "Prospektion",
        "Sondage": "Prospektion",
        "Bohrung": "Prospektion",
        "Rettungsgrabung": "Ausgrabung",
        "Ausgrabung": "Ausgrabung",
        "Baubeobachtung": "Baubeobachtung",
        "Feldbegehung": "Begehung",
        "Zufallsfund": "Zufallsfund",
        "Fundmeldung": "Unklar",
        "Unbestimmt": "Unklar",
    }
    return map_7.get(det, "Unklar")


def expand_compound_phrases(text_value: str) -> list[str]:
    """Expand German coordinated compounds including BJB 'u.' and 3-part lists
    (e.g. 'Pfosten-, Abfall- u. Maukegruben', 'Tuff-, Grauwacke- u. Schieferbruchstücke').
    """
    if not isinstance(text_value, str):
        return []
    # Strip prompt synonym leaks like "(Syn: Kaiserzeit, kaiserzeitlich)" BEFORE splitting on commas!
    cleaned_val = re.sub(r"\s*\(Syn:[^)]*\)", "", text_value, flags=re.IGNORECASE)
    # Handle 3-part or 2-part hyphen coordinations across commas before splitting:
    # e.g. "Pfosten-, Abfall- u. Maukegruben" -> "Pfostengruben, Abfallgruben, Maukegruben"
    def _expand_multi(m: re.Match[str]) -> str:
        prefixes_raw = m.group(1)
        last_word = m.group(2).strip()
        m_sub = re.search(
            r"(bruchstücke|bruchstück|scherben|scherbe|ziegel|gefäße|gefäß|steine|stein|gruben|grube|gräber|grab|reste|rest|funde|fund|befunde|befund)$",
            last_word,
            re.IGNORECASE,
        )
        tail = m_sub.group(1) if m_sub else ""
        prefixes = [p.strip().rstrip("-") for p in re.split(r"[,]", prefixes_raw) if p.strip()]
        out_parts = [(p + tail if tail else p) for p in prefixes]
        out_parts.append(last_word)
        return ", ".join(out_parts)

    cleaned_val = re.sub(
        r"\b((?:[A-ZÄÖÜa-zäöüß]+-\s*,\s*)*[A-ZÄÖÜa-zäöüß]+-)\s*(?:und|u\.)\s+(?:(?:ein|zwei|drei|mehrere|\d+)\s+)?([A-ZÄÖÜa-zäöüß]+)",
        _expand_multi,
        cleaned_val,
    )
    return [x.strip() for x in re.split(r"[,|;]", cleaned_val) if x.strip()]


def parse_raw_fragments(val: Any) -> list[str]:
    """Split a CSV/JSON field (string or stringified list) into clean individual terms."""
    if not isinstance(val, str) or not val.strip() or val.strip() in ("-", "nan", "None"):
        return []
    cleaned_val = val.strip()
    if cleaned_val.startswith("[") and cleaned_val.endswith("]"):
        try:
            parsed = ast.literal_eval(cleaned_val)
            if isinstance(parsed, list):
                res: list[str] = []
                for item in parsed:
                    res.extend(parse_raw_fragments(str(item)))
                return res
        except Exception:
            pass

    res = []
    for part in re.split(r"[,|;]", cleaned_val):
        clean = re.sub(r"\s*\(skos\)", "", part.strip().strip("'\"[]"), flags=re.IGNORECASE).strip()
        if len(clean) > 1 and clean.lower() not in ("none", "nan", "-"):
            res.append(clean)
    return res


class SkosVocabulary:
    """In-memory SKOS index for concept resolution, prompt generation, and record normalization."""

    def __init__(
        self,
        data: dict[str, list[dict[str, Any]]],
        *,
        use_embeddings: bool = False,
        embedding_min_sim: float = 0.76,
        embedding_linker: Any = None,
    ) -> None:
        self.data = data
        self.epoch_lookup: dict[str, str] = {}
        self.befund_lookup: dict[str, str] = {}
        self.fund_lookup: dict[str, str] = {}
        self.all_lookup: dict[str, tuple[str, str]] = {}
        self.concept_map: dict[str, str] = {}
        self.morph_map: dict[str, str] = {}
        self.use_embeddings = use_embeddings
        self.embedding_min_sim = embedding_min_sim
        self._embedding_linker = embedding_linker
        self._embedding_init_failed = False
        self._embedding_cache: dict[tuple[str, str | None], tuple[str | None, str]] = {}
        self._build_indices()

    @classmethod
    def load(
        cls,
        json_path: str | Path | None = None,
        ttl_path: str | Path | None = None,
        *,
        use_embeddings: bool = False,
        embedding_min_sim: float = 0.76,
        embedding_linker: Any = None,
    ) -> "SkosVocabulary":
        j_path = Path(json_path) if json_path else get_vocab_json_path()
        if j_path.is_file():
            data = json.loads(j_path.read_text(encoding="utf-8"))
        else:
            t_path = Path(ttl_path) if ttl_path else get_vocab_ttl_path()
            data = parse_skos_ttl(t_path)
        return cls(
            data,
            use_embeddings=use_embeddings,
            embedding_min_sim=embedding_min_sim,
            embedding_linker=embedding_linker,
        )

    def _get_embedding_linker(self) -> Any:
        if not self.use_embeddings or self._embedding_init_failed:
            return None
        if self._embedding_linker is None:
            try:
                from .embeddings import HybridSkosLinker

                self._embedding_linker = HybridSkosLinker()
            except Exception:
                self._embedding_init_failed = True
                return None
        return self._embedding_linker

    def _build_indices(self) -> None:
        cat_targets = {
            "Datierung": self.epoch_lookup,
            "Befund": self.befund_lookup,
            "Fund": self.fund_lookup,
        }
        for cat_name, items in self.data.items():
            target = cat_targets.get(cat_name, self.fund_lookup)
            for item in items:
                main_term = item.get("term", "").strip()
                if not main_term:
                    continue
                self.concept_map[main_term.lower()] = main_term
                variants = [main_term, re.sub(r"\s*\([^)]*\)", "", main_term).strip()] + list(item.get("alt", []))
                for v in list(variants):
                    if not v:
                        continue
                    v_low = v.lower()
                    self.concept_map[v_low] = main_term
                    if " " not in v_low and len(v_low) >= 4:
                        raw_fold = v_low.replace("äu", "au").replace("ä", "a").replace("ö", "o").replace("ü", "u")
                        self.morph_map.setdefault(raw_fold, main_term)
                        mk = german_morph_key(v_low)
                        if len(mk) >= 4:
                            self.morph_map.setdefault(mk, main_term)
                    if "konstantin der große" in v_low or "constantine the great" in v_low:
                        variants.extend(["Konstantin I.", "Constantin I.", "Konstantin I", "Constantin I", "Constantin"])
                    if "philippus arabs" in v_low or "philip the arab" in v_low:
                        variants.extend(["Philippus I.", "Philippus I"])
                    if "mark aurel" in v_low or "marcus aurelius" in v_low:
                        variants.extend(["Marc Aurel", "Marc Aurel f. Lucilla", "Marc Aurel f. Lucius Verus"])

                for var in variants:
                    if not var:
                        continue
                    var_str = str(var).strip()
                    v_low = var_str.lower()
                    if v_low in NUMISMATIC_STOPWORDS or (len(v_low) < 3 and var_str != "As"):
                        continue
                    target[v_low] = main_term
                    self.all_lookup.setdefault(v_low, (main_term, cat_name))
                    if "konstantin" in v_low:
                        alt_k = v_low.replace("konstantin", "constantin")
                        target[alt_k] = main_term
                        self.all_lookup.setdefault(alt_k, (main_term, cat_name))
                    if "mark aurel" in v_low:
                        alt_m = v_low.replace("mark aurel", "marc aurel")
                        target[alt_m] = main_term
                        self.all_lookup.setdefault(alt_m, (main_term, cat_name))
                    if v_low.endswith("."):
                        no_dot = v_low[:-1]
                        target[no_dot] = main_term
                        self.all_lookup.setdefault(no_dot, (main_term, cat_name))

        # Register epoch adjectives directly so standalone 'römisch' -> 'Römische Zeit' never drifts
        for adj, epoch_label in EPOCH_ADJECTIVE_MAP.items():
            resolved = self.epoch_lookup.get(epoch_label.lower(), epoch_label)
            self.epoch_lookup.setdefault(adj, resolved)
            self.concept_map.setdefault(adj, resolved)
            self.all_lookup.setdefault(adj, (resolved, "Datierung"))
            for end in ("e", "en", "er", "es", "em"):
                self.epoch_lookup.setdefault(adj + end, resolved)
                self.concept_map.setdefault(adj + end, resolved)

    def retrieve_relevant_concepts(self, text: str, *, top_k_per_cat: int = 45) -> dict[str, list[dict[str, Any]]]:
        """Select the most contextually relevant SKOS concepts for a text chunk (saves tokens & boosts precision)."""
        if not text:
            return {c: self.data.get(c, [])[:top_k_per_cat] for c in ("Datierung", "Befund", "Fund")}
        text_low = text.lower()
        tokens = set(re.findall(r"[a-zäöüß]{4,}", text_low))
        result: dict[str, list[dict[str, Any]]] = {}

        for cat in ("Datierung", "Befund", "Fund"):
            scored: list[tuple[int, dict[str, Any]]] = []
            for item in self.data.get(cat, []):
                term = item["term"]
                t_low = term.lower()
                t_clean = re.sub(r"\s*\([^)]*\)", "", t_low).strip()
                score = 0
                if t_clean and t_clean in text_low:
                    score += 10
                for alt in item.get("alt") or []:
                    a_low = alt.lower()
                    if len(a_low) >= 4 and a_low in text_low:
                        score += 8
                # Compound / token suffix overlap (e.g., "Buntmetallfibel" ends with "fibel")
                if len(t_clean) >= 4:
                    for tok in tokens:
                        if tok == t_clean:
                            score += 6
                        elif tok.endswith(t_clean) or (len(tok) >= 6 and t_clean.endswith(tok)):
                            score += 4
                if score > 0:
                    scored.append((score, item))

            scored.sort(key=lambda x: (-x[0], x[1]["term"]))
            picked = [it for _, it in scored[:top_k_per_cat]]
            # Always include a compact core backbone if few direct matches
            if len(picked) < 15:
                seen = {p["term"] for p in picked}
                for item in self.data.get(cat, []):
                    if item["term"] not in seen:
                        picked.append(item)
                        seen.add(item["term"])
                    if len(picked) >= min(25, top_k_per_cat):
                        break
            result[cat] = picked
        return result

    def build_prompt_instruction(self, context_text: str | None = None, *, top_k_per_cat: int = 45) -> str:
        """Build the SKOS reference block for LLM system prompts (optionally focused to top-K concepts for context_text)."""
        source = self.retrieve_relevant_concepts(context_text, top_k_per_cat=top_k_per_cat) if context_text else self.data
        sections: dict[str, list[str]] = {"Datierung": [], "Befund": [], "Fund": []}
        for cat_name in ("Datierung", "Befund", "Fund"):
            for item in source.get(cat_name, []):
                entry = f"- {item['term']}"
                alts = item.get("alt") or []
                if alts:
                    entry += f" (Syn: {', '.join(alts[:2])})"
                sections[cat_name].append(entry)

        return (
            "OFFIZIELLES SKOS-VOKABULAR (VERWENDE DIESE BEGRIFFE BEVORZUGT BEI DER EXTRAKTION UND NORMALISIERUNG):\n\n"
            "=== 1. DATIERUNG / EPOCHEN / KAISER UND HERRSCHER ===\n"
            + "\n".join(sorted(sections["Datierung"]))
            + "\n\n=== 2. BEFUNDE (Immobile / Ortsfeste Strukturen) ===\n"
            + "\n".join(sorted(sections["Befund"]))
            + "\n\n=== 3. FUNDE (Mobile Objekte / Artefakte) ===\n"
            + "\n".join(sorted(sections["Fund"]))
            + "\n"
        )

    def resolve_concept(self, term: str, *, category: str | None = None) -> tuple[str | None, str]:
        """Resolve a free-text term to (skos_label, match_type: 'direct' | 'broader' | 'embedding' | 'none')."""
        if not term or not isinstance(term, str):
            return None, "none"
        clean = re.sub(r"\s*\(Syn:[^)]*\)", "", term, flags=re.IGNORECASE)
        clean = re.sub(r"\s*\(skos\)", "", clean, flags=re.IGNORECASE).strip().strip("'\"[]")
        if not clean or clean in ("-", "nan", "None") or len(clean) < 2:
            return None, "none"

        clean_l = clean.lower()
        if clean_l in self.concept_map:
            return self.concept_map[clean_l], "direct"

        # Automatic German morphological inflection & umlaut resolution (e.g. 'Wohnhäusern' -> 'Wohnhaus', 'Heiligtümern' -> 'Heiligtum (Raum)')
        if " " not in clean_l and len(clean_l) >= 4:
            mk = german_morph_key(clean_l)
            if mk in self.morph_map:
                return self.morph_map[mk], "direct"

        if clean_l in ARCHAEO_ABBREV_SYNONYMS:
            syn_label, _ = ARCHAEO_ABBREV_SYNONYMS[clean_l]
            return self.concept_map.get(syn_label.lower(), syn_label), "broader"

        # Prefix/stem material recovery (e.g. 'Ziegelstück', 'Ziegelfunde' -> 'Ziegel', 'Keramikfunde' -> 'Keramik')
        for stem_prefix, target in (
            ("ziegel", "Ziegel"),
            ("keramik", "Keramik"),
            ("hüttenlehm", "Hüttenlehm"),
            ("knochenbrand", "Knochenbrand"),
            ("sandstein", "Sandstein"),
        ):
            if stem_prefix in clean_l:
                return self.concept_map.get(target.lower(), target), "broader"

        # German compound head decomposition (e.g. "Buntmetallfibel" -> "Fibel", "Kalksteinmauer" -> "Mauer")
        if len(clean_l) >= 7:
            for suf, target in sorted(COMPOUND_SUFFIX_MAP.items(), key=lambda kv: -len(kv[0])):
                if len(suf) >= 4 and clean_l.endswith(suf) and clean_l != suf:
                    return self.concept_map.get(target.lower(), target), "broader"

        is_bc = bool(re.search(r"\bv\.\s*chr\.?", clean_l))
        era = "v. Chr." if is_bc else "n. Chr."

        # Roman dynasty & ceramic horizon phases
        _DYNASTY_LABELS = (
            ("frühflavisch", "Frühflavisch (69–85 n. Chr.)"),
            ("spätflavisch", "Spätflavisch (85–96 n. Chr.)"),
            ("flavisch", "Flavisch (69–96 n. Chr.)"),
            ("augusteisch-tiberisch", "Augusteisch-tiberische Zeit"),
            ("niederbieberhorizont", "Niederbieberhorizont (190–260 n. Chr.)"),
            ("trajanisch", "Trajanisch (98–117 n. Chr.)"),
            ("hadrianisch", "Hadrianisch (117–138 n. Chr.)"),
            ("antoninisch", "Antoninisch (138–192 n. Chr.)"),
            ("severisch", "Severisch (193–235 n. Chr.)"),
        )
        for dk, d_lbl in _DYNASTY_LABELS:
            if dk in clean_l:
                return d_lbl, "broader"

        # Explicit year range (e.g. "etwa 70-80 n. Chr.")
        m_yr = re.search(r"(\d{1,4})\s*[-–]\s*(\d{1,4})\s*([nv]\.\s*chr\.?)", clean_l)
        if m_yr:
            return f"{m_yr.group(1)}–{m_yr.group(2)} {m_yr.group(3).replace('chr', 'Chr.')}", "broader"

        # Compositional "Von ... bis ..." century phrases (e.g. "Mitte bis zweite Hälfte 2. Jahrh.", "Ende 1. bis Anfang 2. Jh.")
        m_vonbis = re.search(
            r"((?:erste[ns]?|zweite[ns]?|dritte[ns]?|vierte[ns]?|letzte[ns]?|\d+\.)\s*(?:hälfte|drittel|viertel)|anfang|mitte|ende|ausgehend(?:e[nsr]?|es)?|früh(?:e[nsr]?|es)?|spät(?:e[nsr]?|es)?)"
            r"(?:\s+(?:des\s+)?(\d{1,2})\.)?"
            r"\s+bis\s+"
            r"((?:erste[ns]?|zweite[ns]?|dritte[ns]?|vierte[ns]?|letzte[ns]?|\d+\.)\s*(?:hälfte|drittel|viertel)|anfang|mitte|ende|ausgehend(?:e[nsr]?|es)?|früh(?:e[nsr]?|es)?|spät(?:e[nsr]?|es)?)"
            r"\s+(?:des\s+)?(\d{1,2})\.\s*(?:jh\.?|jhs\.?|jahrh(?:undert[es]?)?)",
            clean_l,
        )
        if m_vonbis:
            def _norm_q(q: str) -> str:
                q = q.strip()
                q = re.sub(r"^erste[ns]?\b", "1.", q)
                q = re.sub(r"^zweite[ns]?\b", "2.", q)
                q = re.sub(r"^dritte[ns]?\b", "3.", q)
                q = re.sub(r"^vierte[ns]?\b", "4.", q)
                q = re.sub(r"\bhälfte\b", "Hälfte", q)
                q = re.sub(r"\bdrittel\b", "Drittel", q)
                q = re.sub(r"\bviertel\b", "Viertel", q)
                return q[0].upper() + q[1:] if q else q

            q1 = _norm_q(m_vonbis.group(1))
            c1 = m_vonbis.group(2)
            q2 = _norm_q(m_vonbis.group(3))
            c2 = m_vonbis.group(4)
            left_part = f"{q1} {c1}." if c1 else q1
            return f"{left_part} bis {q2} {c2}. Jh. {era}", "broader"

        m_half = re.search(r"(erste|1\.|zweite|2\.)\s*hälfte\s*(?:des\s+)?(\d+)\.\s*(?:jhs?\.?|jahrh(?:undert[es]?)?\.?)", clean_l)
        if m_half:
            num_str = "1." if ("1" in m_half.group(1) or "erste" in m_half.group(1)) else "2."
            cent_num = m_half.group(2)
            skos_term = f"{num_str} Hälfte {cent_num}. Jh. {era}"
            if skos_term.lower() in self.concept_map:
                return self.concept_map[skos_term.lower()], "direct"
            cent_term = f"{cent_num}. Jahrhundert {era}"
            if cent_term.lower() in self.concept_map:
                return self.concept_map[cent_term.lower()], "broader"
            return cent_term, "broader"

        m_crange = re.search(
            r"(\d{1,2})\.\s*(?:und|u\.|bis|[–\-/])\s*(\d{1,2})\.\s*(?:jhs?\.?|jahrh(?:undert[es]?)?\.?)",
            clean_l,
        )
        if m_crange:
            c1, c2 = m_crange.group(1), m_crange.group(2)
            return f"{c1}.–{c2}. Jahrhundert {era}", "broader"

        m_qcent = re.search(r"(anfang|mitte|ende|ausgehend(?:e[nsr]?|es)?)\s+(?:des\s+)?(\d{1,2})\.\s*(?:jhs?\.?|jahrh(?:undert[es]?)?\.?)", clean_l)
        if m_qcent:
            q_lbl = m_qcent.group(1).capitalize()
            return f"{q_lbl} {m_qcent.group(2)}. Jh. {era}", "broader"

        m_cent = re.search(r"(\d+)\.\s*(?:jhs?\.?|jahrh(?:undert[es]?)?\.?)", clean_l)
        if m_cent:
            cent_num = m_cent.group(1)
            skos_term = f"{cent_num}. Jahrhundert {era}"
            if skos_term.lower() in self.concept_map:
                return self.concept_map[skos_term.lower()], "direct"
            return skos_term, "broader"

        if re.search(r"\b[a-z]{1,3}\s*\d{2,4}/\d{3,4}\b|\b\d{3,4}/\d{3,4}\b", clean_l):
            return "Maßnahme", "broader"

        broader_checks = [
            ("amphore", "amphore", "Amphore", "broader"),
            ("niederbieber", "niederbieber", "Niederbieber", "broader"),
            ("alzei", "alzei", "Alzei", "broader"),
            ("gose", "gose", "Gose", "broader"),
            ("arentsburg", "arentsburg", "Arentsburg", "broader"),
            ("holdeurn", "holdeurn", "Holdeurn", "broader"),
            ("hofheim", "hofheim", "Hofheim", "broader"),
            ("mortarium", "mortarium", "Mortarium", "broader"),
            ("reibschüssel", "reibschale", "Reibschale", "broader"),
            ("reibschale", "reibschale", "Reibschale", "broader"),
            ("nemausus-as", "münze (tauschmittel)", "Münze (Tauschmittel)", "broader"),
            ("tegula", "tegula (dachziegel)", "Tegula (Dachziegel)", "broader"),
            ("imbrex", "imbrex", "Imbrex", "direct"),
            ("krug", "krug", "Krug", "broader"),
            ("krüge", "krug", "Krug", "broader"),
            ("topf", "topf (behälter)", "Topf (Behälter)", "broader"),
            ("töpfe", "topf (behälter)", "Topf (Behälter)", "broader"),
            ("schüssel", "schüssel", "Schüssel", "broader"),
            ("schale", "schale", "Schale", "broader"),
            ("villa rustica", "villa rustica", "Villa rustica", "direct"),
        ]
        if re.search(r"\bdrag\.\s*\d+", clean_l):
            return self.concept_map.get("terra sigillata", "Terra Sigillata"), "broader"
        for needle, key, fallback, mtype in broader_checks:
            if needle in clean_l:
                return self.concept_map.get(key, fallback), mtype

        for w in clean_l.split():
            if len(w) >= 4 and w in self.concept_map:
                return self.concept_map[w], "broader"

        # Optional dense + lexical Hybrid-RRF embedding fallback for semantic paraphrases
        if self.use_embeddings and len(clean_l) >= 4:
            cache_key = (clean_l, category)
            if cache_key in self._embedding_cache:
                return self._embedding_cache[cache_key]
            linker = self._get_embedding_linker()
            if linker is not None:
                try:
                    hits = linker.link(clean, category=category, top_k=1)
                    if hits and float(hits[0].get("dense_sim", 0.0)) >= self.embedding_min_sim:
                        res = (str(hits[0]["term"]), "embedding")
                        self._embedding_cache[cache_key] = res
                        return res
                except Exception:
                    pass
            self._embedding_cache[cache_key] = (None, "none")

        return None, "none"

    def normalize_items_list(self, text_value: str, primary_lookup: dict[str, str] | None = None) -> list[str]:
        if not text_value or not isinstance(text_value, str) or text_value.strip() in ("-", "nan", "None"):
            return []

        raw_items = expand_compound_phrases(text_value)
        normalized: list[str] = []

        for item in raw_items:
            clean_no_syn = re.sub(r"\s*\(Syn:[^)]*\)", "", item.strip(), flags=re.IGNORECASE)
            clean_no_skos = re.sub(r"\s*\(skos\)", "", clean_no_syn, flags=re.IGNORECASE).strip()
            if not clean_no_skos:
                continue
            clean_lower = clean_no_skos.lower()
            std_term = None

            if clean_lower in ARCHAEO_ABBREV_SYNONYMS:
                std_term = ARCHAEO_ABBREV_SYNONYMS[clean_lower][0]
            elif primary_lookup and clean_lower in primary_lookup:
                std_term = primary_lookup[clean_lower]
            elif clean_lower in self.all_lookup:
                std_term = self.all_lookup[clean_lower][0]
            else:
                stemmed = stem_german_word(clean_lower)
                if primary_lookup:
                    for key, val in primary_lookup.items():
                        if stem_german_word(key) == stemmed:
                            std_term = val
                            break
            if not std_term:
                for stem_prefix, target in (
                    ("ziegel", "Ziegel"),
                    ("keramik", "Keramik"),
                    ("hüttenlehm", "Hüttenlehm"),
                    ("knochenbrand", "Knochenbrand"),
                ):
                    if stem_prefix in clean_lower:
                        std_term = self.concept_map.get(target.lower(), target)
                        break
            if not std_term:
                for suf, target in COMPOUND_SUFFIX_MAP.items():
                    if clean_lower == suf or (len(suf) >= 4 and clean_lower.endswith(suf)):
                        std_term = target
                        break

            final_str = f"{std_term} (SKOS)" if std_term else item.strip()
            if final_str and final_str != "-":
                normalized.append(final_str)

        seen: set[str] = set()
        dedup: list[str] = []
        for it in normalized:
            if it not in seen:
                seen.add(it)
                dedup.append(it)
        return dedup

    def postprocess_record(self, item: dict[str, Any]) -> dict[str, Any]:
        """Clean place names, split dating adjectives, re-classify terms, and deduplicate."""
        if not isinstance(item, dict):
            return item

        item["ort"] = clean_ort(item.get("ort"))
        if item.get("kreis") and str(item.get("kreis")).strip().lower() in INVALID_ORTS:
            item["kreis"] = "-"

        # 2. Normalization (+ fallback to *_roh if *_norm only contained generic 'Fund'/'-')
        d_list = self.normalize_items_list(str(item.get("datierung_norm", "")), self.epoch_lookup)
        b_list = self.normalize_items_list(str(item.get("befunde_norm", "")), self.befund_lookup)
        f_list = self.normalize_items_list(str(item.get("funde_norm", "")), self.fund_lookup)

        # Rescue raw finds if funde_norm collapsed to generic 'Fund' or empty
        if not [x for x in f_list if re.sub(r"\s*\(skos\)", "", x, flags=re.IGNORECASE).strip().lower() not in NUMISMATIC_STOPWORDS]:
            raw_f = str(item.get("funde_roh", "") or "").strip()
            if raw_f and raw_f != "-":
                f_list = self.normalize_items_list(raw_f, self.fund_lookup)

        # Guard against LLM drifting plain 'römisch' -> 'Frühgeschichte' or 'Frührömisch'
        raw_d = str(item.get("datierung_roh", "") or "").lower()
        if "römisch" in raw_d and "früh" not in raw_d and "vorgeschicht" not in raw_d:
            d_list = [
                "Römische Zeit (SKOS)" if re.sub(r"\s*\(skos\)", "", x, flags=re.IGNORECASE).strip().lower() in ("frühgeschichte", "vorgeschichte", "frührömisch", "frührömische zeit") else x
                for x in d_list
            ]
            if not any("römisch" in x.lower() for x in d_list):
                d_list.insert(0, "Römische Zeit (SKOS)")

        new_b_list: list[str] = []
        for b in b_list:
            epoch_prefix, noun_rem = extract_dating_prefix(b)
            if epoch_prefix:
                match_epoch = self.epoch_lookup.get(epoch_prefix.lower(), epoch_prefix)
                d_list.append(f"{match_epoch} (SKOS)")
                if noun_rem:
                    new_b_list.extend(self.normalize_items_list(noun_rem, self.befund_lookup))
            else:
                new_b_list.append(b)
        b_list = new_b_list

        new_f_list: list[str] = []
        for f in f_list:
            epoch_prefix, noun_rem = extract_dating_prefix(f)
            if epoch_prefix:
                match_epoch = self.epoch_lookup.get(epoch_prefix.lower(), epoch_prefix)
                d_list.append(f"{match_epoch} (SKOS)")
                if noun_rem:
                    new_f_list.extend(self.normalize_items_list(noun_rem, self.fund_lookup))
            else:
                new_f_list.append(f)
        f_list = new_f_list

        full_item_text = (
            f"{item.get('datierung_roh', '')} {item.get('befunde_roh', '')} "
            f"{item.get('funde_roh', '')} {item.get('massnahme_id', '')}"
        )
        # Preserve Terra Sigillata when abbreviated as "TS-Schüssel" / "TS-Teller" / "TS-Napf" / "TS-Reibschüssel"
        if re.search(r"\bTS-[A-ZÄÖÜa-zäöüß]+|\bTerra\s+sigillata\b", full_item_text, re.IGNORECASE):
            f_list.append("Terra Sigillata (SKOS)")
        # Preserve named Roman pottery types like "Chenet 320", "Drag. 29/37", "Hofh. 122", "Haltern 98a"
        for m_typ in re.finditer(r"\b(Chenet\s*\d+[a-z]?|Hofh\.?\s*\d+[a-z]?|Haltern\s*\d+[a-z]?)\b", full_item_text, re.IGNORECASE):
            f_list.append(m_typ.group(1).strip())

        is_ts_potter_ctx = bool(
            re.search(r"\b(?:Art\s+des|Töpfer|Werkstatt|Stil\s+des|La\s+Graufesenque|Rheinzabern|Blickweiler|La\s+Madeleine)\b", full_item_text, re.IGNORECASE)
            and not re.search(r"\b(?:Kaiser|Septimius|Münze|Denar|Sesterz|Antoninian|Follis|Solidus|As)\b", full_item_text, re.IGNORECASE)
        )
        for emp_key, emp_label in ROMAN_EMPERORS_DICT.items():
            if emp_key.lower() in ("severus", "germanicus", "vitalis", "marcus") and is_ts_potter_ctx:
                continue
            if re.search(r"\b" + re.escape(emp_key) + r"\b", full_item_text, re.IGNORECASE):
                d_list.append(f"{emp_label} (SKOS)")

        final_f_list: list[str] = []
        for f in f_list:
            clean_key = re.sub(r"\s*\(skos\)", "", f, flags=re.IGNORECASE).strip().lower()
            if clean_key in NUMISMATIC_STOPWORDS or (len(clean_key) < 3 and clean_key != "as"):
                continue
            if (
                clean_key in self.epoch_lookup
                or clean_key in ROMAN_EMPERORS_DICT
                or (clean_key in self.all_lookup and self.all_lookup[clean_key][1] == "Datierung")
            ):
                d_list.append(f)
            elif clean_key in self.befund_lookup and clean_key not in self.fund_lookup:
                b_list.append(f)
            else:
                final_f_list.append(f)
        f_list = final_f_list

        # Guard architectural features (Ofen, Feuerstelle, Herdstelle, Kalkofen) from being moved to funde!
        _STRICT_BEFUNDE = {"ofen", "ofen (vorrichtung)", "töpferofen", "kalkofen", "ziegelofen", "feuerstelle", "herdstelle"}
        final_b_list: list[str] = []
        for b in b_list:
            clean_key = re.sub(r"\s*\(skos\)", "", b, flags=re.IGNORECASE).strip().lower()
            if clean_key in NUMISMATIC_STOPWORDS or clean_key in NON_ARCHAEO_BEFUNDE or (len(clean_key) < 3 and clean_key != "as"):
                continue
            if (
                clean_key in self.epoch_lookup
                or clean_key in ROMAN_EMPERORS_DICT
                or (clean_key in self.all_lookup and self.all_lookup[clean_key][1] == "Datierung")
            ):
                d_list.append(b)
            elif clean_key in self.fund_lookup and clean_key not in self.befund_lookup and clean_key not in _STRICT_BEFUNDE:
                f_list.append(b)
            else:
                final_b_list.append(b)
        b_list = final_b_list

        _EMPTY_PLACEHOLDERS = {
            "keine angaben", "keine angabe", "ohne funde", "keine funde", "kein fund",
            "ohne datierende funde", "keine datierenden funde", "ohne befunde",
            "keine befunde", "kein befund", "ohne befund", "unbekannt", "nicht angegeben", "n/a",
            "fund (objekt)", "fund", "befund", "flur",
        }
        raw_dat_low = str(item.get("datierung_roh", "") or "").lower()
        full_low = full_item_text.lower()

        # Catch common BJB epoch abbreviations missed in raw text ("kelt.", "röm.", "vorgesch.")
        if re.search(r"\bkelt(?:isch\w*|\.)", full_low):
            d_list.append("Latènezeit (SKOS)")
        if re.search(r"\bröm\.(?!\s*eisenzeit)", raw_dat_low):
            d_list.append("Römische Zeit (SKOS)")

        def _dedup(lst: list[str], *, is_dating: bool = False) -> list[str]:
            by_key: dict[str, str] = {}
            order: list[str] = []
            for x in lst:
                val = re.sub(r"\s*\(Syn:[^)]*\)", "", str(x), flags=re.IGNORECASE).strip()
                if not val or val == "-":
                    continue
                if is_dating and val.lower().startswith("römische eisenzeit") and "römische eisenzeit" not in raw_dat_low:
                    val = "Römische Zeit (SKOS)"
                # Guard: never map "kelt." to "Germanisch" when "german" isn't in text
                if is_dating and val.lower().startswith("germanisch") and "german" not in full_low:
                    continue
                clean_key = re.sub(r"\s*\(skos\)", "", val, flags=re.IGNORECASE).strip()
                ck_low = clean_key.lower()
                if (
                    ck_low in NUMISMATIC_STOPWORDS
                    or ck_low in _EMPTY_PLACEHOLDERS
                    or (len(clean_key) < 3 and clean_key != "As")
                ):
                    continue
                if ck_low not in by_key:
                    by_key[ck_low] = val
                    order.append(ck_low)
                elif "(skos)" in val.lower() and "(skos)" not in by_key[ck_low].lower():
                    by_key[ck_low] = val
            return [by_key[k] for k in order]

        item["datierung_norm"] = ", ".join(_dedup(d_list, is_dating=True)) or "-"
        item["befunde_norm"] = ", ".join(_dedup(b_list)) or "-"
        item["funde_norm"] = ", ".join(_dedup(f_list)) or "-"
        return item
