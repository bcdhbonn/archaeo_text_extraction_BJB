# HECTOR-Begriffsliste: Grabensembles Tairkap & Pestjenfi — Verifizierte URI-Tabelle

Geprüft gegen den Live-HECTOR-Skosmos-Server (`https://vocabs.bcdh.uni-bonn.de/hector/de/`) sowie **Pleiades** (`https://pleiades.stoa.org/`).  
Alle fehlenden Konzepte (DE + EN) wurden als SKOS-Turtle-Blöcke mit exakten `skos:broader`-URIs in [hector_local_extensions.ttl](hector_local_extensions.ttl) hinterlegt (bereit für den Push ins HECTOR-GitHub-Repo).

---

## 1. Übersicht (34 Begriffe aus `Begriffe ohne HECTOR-URI`)

| Nr. | Kategorie | Begriff (DE) | Vorschlag (EN) | Status | HECTOR-Konzept / Einordnung | Offizielle HECTOR-URI / Neue URI + `skos:broader` / Pleiades |
| :-: | :--- | :--- | :--- | :-: | :--- | :--- |
| 1 | Material | Farbpigmente (Bemalung) | pigments (painting) | 🆕 | **Neu**: `Farbpigment` unter *Material* | Neu: `lvr:concept_aem_farbpigment`<br>`skos:broader` → `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_b2501d30` |
| 2 | Material | **Fayence** | faience | ✅ | **Fayence** | `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_538079f3` |
| 3 | Material | **Glas (Einlagen)** | glass (inlays) | ✅ | **Glas** | `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_55f972de` |
| 4 | Material | **Gold (Vergoldung)** | gold (gilding) | ✅ | **Gold** *(Technik s. Nr. 34)* | `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_34a5ac42` |
| 5 | Material | Grundierung | ground layer | 🆕 | **Neu**: `Grundierung` unter *Material* | Neu: `lvr:concept_aem_grundierung`<br>`skos:broader` → `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_b2501d30` |
| 6 | Material | **Holz** | wood | ✅ | **Holz** | `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_734554e4` |
| 7 | Material | **Lapislazuli** *(unsicher)* | lapis lazuli | ✅ | **Lapislazuli** | `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_cce0369d` |
| 8 | Material | **Leinen** | linen | ✅ | **Leinen** *(auch `Flachs`: `concept_c87f64c8`)* | `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_20788b04` |
| 9 | Material | **Mumie (menschl. Überreste)** | mummy (human remains) | ✅ | **Mumie** *(alternativ `Skelett`: `concept_lvr_a5d18359`)* | `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_c396c8a6` |
| 10 | Material | **Stuck** | stucco | ✅ | **Stuck** | `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_lvr_3948cd37` |
| 11 | Material | Sykomore (*Ficus sycomorus*) | sycamore fig wood | 🆕 | **Neu**: `Sykomore (Ficus sycomorus)` unter *Holz* | Neu: `lvr:concept_aem_sykomore`<br>`skos:broader` → `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_734554e4` |
| 12 | Material | **Textil** | textile | 🟡 | **Textilfaser** *(oder `Textilerzeugnis`: `concept_lvr_6d0eb1e8`)* | `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_lvr_4c8b5ecc` |
| 13 | Objektart | Anthropoider Sarg | anthropoid coffin | 🆕 | **Neu**: `Anthropoider Sarg` unter *Sarg* | Neu: `lvr:concept_aem_anthropoider_sarg`<br>`skos:broader` → `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_69e04a8c` |
| 14 | Objektart | Kanopenkasten | canopic chest | 🆕 | **Neu**: `Kanopenkasten` unter *Kasten* | Neu: `lvr:concept_aem_kanopenkasten`<br>`skos:broader` → `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_lvr_3529d78a` |
| 15 | Objektart | Kastensarg (Pfostensarg) | box coffin with corner posts | 🆕 | **Neu**: `Kastensarg` (`altLabel`: *Pfostensarg*) unter *Sarg* | Neu: `lvr:concept_aem_kastensarg`<br>`skos:broader` → `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_69e04a8c` |
| 16 | Objektart | **Mumie** | mummy | ✅ | **Mumie** | `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_c396c8a6` |
| 17 | Objektart | Mumienaufnäher | mummy appliqué | 🆕 | **Neu**: `Mumienaufnäher` unter *Mumie* | Neu: `lvr:concept_aem_mumienaufnaeher`<br>`skos:broader` → `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_c396c8a6` |
| 18 | Objektart | Mumiennetz (Perlennetz) | mummy bead net | 🆕 | **Neu**: `Mumiennetz` (`altLabel`: *Perlennetz*) unter *Mumie* | Neu: `lvr:concept_aem_mumiennetz`<br>`skos:broader` → `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_c396c8a6` |
| 19 | Objektart | **Sarg** | coffin | ✅ | **Sarg** *(auch `Sarkophag`: `concept_d5445979`)* | `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_69e04a8c` |
| 20 | Objektart | Sarg in Gestalt des Osiris | Osiris-shaped coffin | 🆕 | **Neu**: `Sarg in Gestalt des Osiris` unter *Sarg* | Neu: `lvr:concept_aem_osirissarg`<br>`skos:broader` → `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_69e04a8c` |
| 21 | Objektart | Scheinmumie | pseudo-mummy | 🆕 | **Neu**: `Scheinmumie` unter *Mumie* | Neu: `lvr:concept_aem_scheinmumie`<br>`skos:broader` → `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_c396c8a6` |
| 22 | Epoche | **25.–26. Dynastie (Spätzeit)** | 25th–26th Dynasty (Late Period) | ✅ | **25. Dynastie** + **26. Dynastie** + **Spätzeit des Alten Ägyptens** | `http://vocabs.bcdh.uni-bonn.de/hector_epochs/c_68a3e900`<br>`http://vocabs.bcdh.uni-bonn.de/hector_epochs/c_00560efd`<br>`http://vocabs.bcdh.uni-bonn.de/hector_epochs/c_9e5d497a` |
| 23 | Epoche | **26. Dynastie („Saiten“, Spätzeit)** | 26th Dynasty (Saite, Late Period) | ✅ | **26. Dynastie** *(+ Spätzeit des Alten Ägyptens)* | `http://vocabs.bcdh.uni-bonn.de/hector_epochs/c_00560efd`<br>`http://vocabs.bcdh.uni-bonn.de/hector_epochs/c_9e5d497a` |
| 24 | Ort | **Theben (Ägypten)** | Thebes (Egypt) / *Diospolis Magna* | 🌐 | **Pleiades (verifiziert)** *(⚠️ `concept_1dd9c977` in HECTOR ist griech. Theben!)* | Pleiades: `https://pleiades.stoa.org/places/786017`<br>(Koordinaten: `25.6648° N, 32.6319° E`)<br>Neu in TTL: `lvr:concept_aem_theben_aegypten` |
| 25 | Ort | **Theben-West** | Western Thebes / *Theban Necropolis* | 🌐 | **Pleiades (verifiziert)** — *Theban necropolis* (direkt verknüpft mit `786017`) | Pleiades: `https://pleiades.stoa.org/places/836839127`<br>(Koordinaten: `25.7169° N, 32.6061° E`)<br>Neu in TTL: `lvr:concept_aem_theben_west` |
| 26 | Ereignistyp | **Dokumentation** | documentation | 🟡 | **Technische Dokumentation** *(falls generisches `eventType` nötig, neu in `hector_3d_documentation`)* | `http://vocabs.bcdh.uni-bonn.de/hector_3d_documentation/concept_f680c28a` |
| 27 | Ereignistyp | **Photogrammetrie** | photogrammetry | ✅ | **Photogrammetrie** *(bereits unter *Messverfahren* vorhanden!)* | `http://vocabs.bcdh.uni-bonn.de/hector_3d_documentation/concept_681bda2d` |
| 28 | Rolle | Registrar | registrar | ⚪ | Rollen-Facette in HECTOR noch nicht angelegt (ggf. über MARC Relators / Getty AAT) | *(noch kein HECTOR-Parent)* |
| 29 | Rolle | Wissenschaftliche Begleitung | scholarly advisor | ⚪ | Rollen-Facette in HECTOR noch nicht angelegt | *(noch kein HECTOR-Parent)* |
| 30 | Digital Resource | Text (Referenzdaten) | text (reference data) | ⚪ | Über Europeana Data Model (`edm:type = TEXT`) abdecken | *(nicht in HECTOR)* |
| 31 | Technik | **bemalt** | painted | 🟡 | **Malerei** | `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_lvr_52695fe3` |
| 32 | Technik | grundiert | primed | 🆕 | Als `altLabel` unter **Grundierung** (`lvr:concept_aem_grundierung`) erfasst | `lvr:concept_aem_grundierung` |
| 33 | Technik | **stuckiert** | stuccoed | 🟡 | **Stuck** *(Material)* | `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/concept_lvr_3948cd37` |
| 34 | Technik | vergoldet | gilded | 🆕 | **Neu**: `Vergoldung` (`altLabel`: *vergoldet*) unter *Techniken, Stile & Warengruppen* | Neu: `lvr:concept_aem_vergoldung`<br>`skos:broader` → `http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/facet_techniques_styles_wares` |

---

## 2. Hinweis zum Sheet `Farben (MDS, Information)`

- Enthaltene Farben: `blau`, `braun`, `gelb`, `grün`, `ocker`, `rot`, `rotbraun`, `schwarz`, `weiß`.
- **Tippfehler in der Excel-Quelle (Zeile 11)**: `weß` bei `ÄM 51/02` → sollte zu `weiß` korrigiert werden.
