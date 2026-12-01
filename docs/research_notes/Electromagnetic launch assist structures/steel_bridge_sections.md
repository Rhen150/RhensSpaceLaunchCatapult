# Steel bridge, truss and viaduct sections for an inclined high-speed launch track across ravines

Scope: structural types, spans, depth ratios, member layouts, pier heights and pier designs for a
steel-dominated guideway carrying a 200-300 m/s electromagnetic launch sled (multi-hundred-tonne
sled + rocket) up a mountain slope, where the ground drops far below the track. Output feeds a 3D
concept model. All units SI.

Research note: about 25 tool calls. Several primary PDFs (UT Austin maglev thesis, FRA Transrapid
report, Max Boegl guideway catalogue) refused the fetch (certificate error / HTTP 403), so some
Transrapid figures below come from search-result extracts and are flagged as such. One primary
design guide (Rail Baltica RBDG-MAN-017-0113) was downloaded and read in full text.

## 1. Which bridge types suit a very stiff, low-deflection guideway, and what deflection limits apply?

### Takeaway
Real high-speed rail practice favours continuous, short-to-medium spans (20-50 m) with deck stiffness
set by serviceability, not strength: L/600 is only the safety floor, and passenger comfort, deck
acceleration, twist and end-rotation limits govern in practice. Maglev guideways are stiffer still.
Transrapid double-span beams of about 2 x 31 m are held to live-load deflections of roughly 4-6.5 mm,
which is about L/4800 to L/8000. Long gorge crossings use deck arches or cantilever trusses (Garabit
165 m, Viaur 220 m, Mala Rijeka 150.8 m continuous truss), but a 220 m arch "flexes freely when a
train passes", which is the wrong behaviour for a precision launch rail.

### Cited Findings
**Eurocode / high-speed rail deformation criteria**
- EN 1990 Annex A2: total vertical deflection along any track under rail traffic is capped at L/600 (with dynamic factor); this is a safety check and is less strict than the separate passenger-comfort limits in A2.4.4.3, where allowable deflection depends on train speed and permissible coach-body acceleration (Figure A2.3) — [search extract of EN 1990 A2 sources, incl. EN 1990:2002/A1](https://ndl.ethernet.edu.et/bitstream/123456789/87977/56/EN%201990_2002_A1_2005.pdf); [MATEC conference paper](https://www.matec-conferences.org/articles/matecconf/pdf/2015/05/matecconf_evaces2015_08001.pdf)
- Deck twist governed by EN 1990 A2.4.4.2.2 / Table A2.7; end rotations of non-ballasted decks limited separately — [idoc copy of "Design performance requirements for rail bridges in EN 1990 Annex A2"](https://idoc.pub/documents/1-2-3-design-performance-requirements-for-rail-bridges-in-en-1990-annex-a2-zpnxyo90eglv)
- An older Eurocode presentation cites an L/800 figure for speeds under 80 km/h — [EN 1991 Tschumi, JRC 2008](https://eurocodes.jrc.ec.europa.eu/sites/default/files/2022-06/EN1991_9_Tschumi.pdf)
- Rail Baltica (EU high-speed line, primary design guide) applies: deck vertical acceleration per EN 1990 A2.4.4.2.1 recommended values; deck twist per A2.4.4.2.2 with the extra rule "high speed train at full line speed (incl. dynamic factor): maximum twist t3 = 1.2"; where expansion devices, switches or other track discontinuities cannot be kept more than 3 m from a deck end, deck-end rotation is controlled "by limiting the maximum deflection of the bridge deck to L/1200"; passenger comfort level "Very Good", bv = 1.0 m/s² vertical acceleration inside the coach — [Rail Baltica RBDG-MAN-017-0113, §3.2](https://www.railbaltica.org/wp-content/uploads/2025/09/RBDG-MAN-017-0113_RailwaySubstructurePart3-BridgesOverpassesTunnelsAndSimilarStructures.pdf)
- Rail Baltica rail-structure-interaction (RSI) parameters per EN 1991-2 6.5.4.4: rail-to-deck slip displacement u0 = 2 mm (ballast), u0 = 0.5 mm for slab track; ballast longitudinal resistance 20 kN/m unloaded, 60 kN/m loaded — [Rail Baltica guide, §3.2](https://www.railbaltica.org/wp-content/uploads/2025/09/RBDG-MAN-017-0113_RailwaySubstructurePart3-BridgesOverpassesTunnelsAndSimilarStructures.pdf)
- Rail Baltica structural preferences: "integral bridges without bearings and joints are preferred"; "continuous decks are preferred over multiple single span deck"; spans up to 20 m solid slab; 20-50 m wide single or double T-beams; viaducts with spans above 50 m preferably prestressed concrete single box girders (two tracks); intermediate supports continuous with no bearings unless exceptional; 0.75 m access clearance from girder ends to bearings; bearings must be adjustable and replaceable — [Rail Baltica guide, §3.5-3.7](https://www.railbaltica.org/wp-content/uploads/2025/09/RBDG-MAN-017-0113_RailwaySubstructurePart3-BridgesOverpassesTunnelsAndSimilarStructures.pdf)

**Maglev guideway deflection criteria**
- Transrapid guideway review lists a range of proposed span/deflection ratios: L/500, L/1000, L/1500, L/1750, L/2000, L/2500, L/3000 and L/4000 — [Yaghoubi et al., "Maglev", InTech](https://cdn.intechopen.com/pdfs/34787/InTech-Maglev.pdf) (search extract)
- Chinese standard limit for simply supported girders under maglev loads: vertical deflection/span ≤ 1/3800 (cited in a 25 m variable-stiffness girder study) — search extract, source paper not opened; treat as indicative.
- A Shanghai-line paper: "guideway girder with a span-length of approx. 2 x 31 m has to limit deformations as a result of live load", with a live-load deflection limit of about 6.5 mm (≈ L/4770) — [Promet/Traffic paper, fpz.hr](https://traffic.fpz.hr/index.php/PROMTT/article/download/877/728) (search extract)
- A UT Austin thesis on modular maglev steel guideways gives a deflection limit of 3.9 mm for two-span 31 m guideways (≈ L/7950); the sentence context in the extract was unclear — [Thermal Effects on Modular Maglev Steel Guideways, UT Austin](https://repositories.lib.utexas.edu/server/api/core/bitstreams/3871a293-95ff-4f47-bba2-17938b2e4faa/content) (search extract only; fetch failed with a certificate error)

**Long-span gorge types (historic steel)**
- Garabit (Eiffel, 1884): two-hinged truss arch, span 165 m, rise 52 m, height 122-124 m above river, total length 564.69 m, highest pier 89.64 m, steel weight 3,249 t (Structurae) to 3,587 t (Wikipedia); the arch narrows in plan as it rises but deepens — [Structurae](https://structurae.net/en/structures/garabit-viaduct); [Wikipedia](https://en.wikipedia.org/wiki/Garabit_viaduct); [Grace's Guide](https://gracesguide.co.uk/Garabit_Viaduct)
- Viaur (Bodin, 1895-1902): steel cantilever truss (often called an arch), main span 220 m, height 116 m above valley floor, total length 410 m (Structurae) or ~460 m (most others), ~3,800 t of metal; SNCF notes "depending on temperature and wind conditions, the viaduct's central arch flexes freely when a train passes over it" — [Structurae](https://structurae.net/en/structures/viaur-viaduct); [Grace's Guide](https://www.gracesguide.co.uk/Viaduc_du_Viaur); [SNCF](https://www.groupe-sncf.com/en/group/history-archives/viaur-viaduct-historical-monument)
- Mala Rijeka (Montenegro, rail): continuous steel through-truss on reinforced concrete piers, spans 81.2 + 92.8 + 150.8 + 92.8 + 81.2 m = 498.8 m; height above valley ~198-200 m; tallest pier 137.5 m (Structurae) or ~139 m (Wikipedia) — [Structurae](https://structurae.net/en/structures/mala-rijeka-viaduct); [Wikipedia](https://en.wikipedia.org/wiki/Mala_Rijeka_Viaduct)

### Inferences
- For 200-300 m/s, the EN 1990 A2 comfort chart (built for trains up to about 350 km/h ≈ 97 m/s) cannot simply be read off; the launch track sits 2-3 times beyond its speed range. The defensible design target is the maglev band, about L/4000 to L/8000 live-load deflection on short (25-35 m) continuous spans.
- A long-span arch or cantilever (Garabit/Viaur class) is a poor primary guideway: its live-load and thermal deflections at the crown are large in absolute terms. The realistic concept is a stiff short-span continuous girder or truss *carried on* a long-span arch or truss (the Garabit layout: deck on spandrel posts over the arch), so the precision beam spans only 20-35 m between posts.
- Dynamic amplification: a moving load at speed v over span L excites the span when v/(2 f1 L) approaches resonance-relevant values. For L = 31 m and v = 250 m/s the load crosses a span in 0.12 s (≈ 8 Hz forcing). A guideway span with a first bending frequency around 5-10 Hz would sit right in that band, so very high first frequencies (short, deep, continuous spans) or detailed dynamic analysis is implied. This is an engineering inference, not a cited criterion.
- Box sections beat open trusses for torsion and twist control (twist t3 = 1.2 mm per 3 m base at line speed is tight). A truss only works for the guideway if its deck is a closed box or has heavy lateral and sway bracing.

### Gaps
- No numeric EN 1990 Table A2.7 twist values (t1/t2/t3) or EN 1991-2 6.5.4 end-rotation values were retrieved from the primary text. From recall (unverified): twist limits of about 4.5 / 3.0 / 1.5 mm per 3 m for speed bands up to 120, 120-200 and above 200 km/h; deck vertical acceleration limits of 3.5 m/s² (ballasted) and 5 m/s² (direct-fastened). Verify against EN 1990 A2 before quoting.
- SCMaglev / Chuo Shinkansen: the Yamanashi test line uses three guideway sidewall types (panel, beam and direct-attached coil) and the line is 42.8 km long since 2013, but no viaduct span, girder depth or deflection criterion was found in English sources ([Wikipedia Chūō Shinkansen](https://www.wikipedia.org/wiki/Chuo_Shinkansen); [RSSB SPARK record](https://www.rssb.co.uk/spark/sparkitem/pb002501)). Japanese-language JR Central / RTRI papers would be needed.

## 2. Real examples with numbers (HSR / maglev steel guideways, mountain railway trusses, funicular viaducts, inclined bridges)

### Takeaway
The best-documented precision guideway geometry is Transrapid: about 31 m spans (double-span beams on
three supports, 2 x 31 m), an Emsland-type steel section about 2.8 m wide and 2.15 m deep (span/depth
≈ 14), and Shanghai hybrid girders 21.7-24.8 m long. Mountain gorge precedents give scale: piers to
~90-140 m, steel trestle towers to ~100 m, arch spans 55-220 m. The steepest inclined steel bridges
in service are Swiss funicular bridges, e.g. the Stoosbahn's 146 m steel bridge at 11 degrees, sitting
on PTFE sliding bearings.

### Cited Findings
**Transrapid**
- Emsland test facility (TVE): double-span beams on three supports with spans up to 2 x 31 m — [maglevhub Transrapid TVE](https://maglevhub.com/transrapid/test-facility/)
- Emsland-type guideway shape 2,800 mm wide x 2,150 mm deep (modelled in a 25 m single-span thermal study; "indicative rather than exact 31 m beam geometry") — [UT Austin thesis](https://repositories.lib.utexas.edu/server/api/core/bitstreams/3871a293-95ff-4f47-bba2-17938b2e4faa/content) (search extract)
- Emsland: 5 km steel guideway in the northern turning loop; the article covers manufacturing of the steel stator components and guideway (Raschbichler, ETR 33(6), 1984, pp. 487-492) — [OSTI record](https://www.osti.gov/etdeweb/biblio/5795132)
- First-generation concrete guideway beam at Emsland modelled at 24.768 m length — [Schneider et al. 2022, Univ. Stuttgart](https://elib.uni-stuttgart.de/bitstream/11682/12839/3/SchneiderEtAl22b.pdf) (search extract)
- Shanghai: hybrid guideway girder Type I 21.7-24.8 m; Type II 12.4 m; 6.2 m girders on bridges — [Promet/Traffic paper](https://traffic.fpz.hr/index.php/PROMTT/article/download/877/728) (search extract)
- Max Boegl hybrid guideway: steel parts not mandatory for operation replaced by concrete, saving about 75% of steel weight; consoles and functional modules (the stator/guidance rail mounting parts) remain steel — [Max Boegl catalogue on ArchiExpo](https://pdf.archiexpo.com/pdf/max-boegl/mgb-maglev-guideway-boegl/59913-265822.html) (search extract; fetch blocked)
- Every 1 m of Shanghai guideway carries 14 m of cable (stator winding) — [ENR, "Shanghai's Express Train"](https://enr.com/articles/29902-shanghai-s-express-train)

**Steel trestle viaducts (tall lattice towers)**
- Kinzua (1882, wrought iron, Chanute): 20 towers, 92 m (301 ft) high, 625 m long, deck 3.0 m wide; tallest tower base 59 m (193 ft) wide; each tower of four "Phoenix column" legs; 1,408 t of wrought iron; 110 sandstone masonry footings; design load 241 t; built in 94 working days with a crew of 40, no scaffolding — [Wikipedia, Kinzua Bridge](https://en.wikipedia.org/wiki/Kinzua_Bridge)
- Kinzua (1900 steel rebuild, Grimm): 3,046 t steel; towers anchored with bolts to concrete anchor blocks (reused 1882 bolts, later a factor in the 2003 tornado collapse) — [Wikipedia](https://en.wikipedia.org/wiki/Kinzua_Bridge)
- Goteik (Myanmar, 1899-1900, Pennsylvania Steel Co.): 689 m long; 15 towers each 12 m long along the track plus one 24 m double tower; 10 deck-truss spans of 37 m between towers; 6 plate-girder spans of 18 m; one 12 m approach span; height 102 m from rail to ground at the tallest tower — [Wikipedia, Goteik viaduct](https://en.wikipedia.org/wiki/Goteik_viaduct); [Structurae](https://structurae.net/structures/20052859)

**Mountain arches (masonry/concrete, for scale only)**
- Wiesen Viaduct (Rhaetian Railway, 1906-09): main arch 55 m span, rise 33.34 m, height 88.9 m, length ~210 m, side spans 20 m, deck 3.7-4.0 m wide — [Wikipedia](https://en.wikipedia.org/wiki/Wiesen_Viaduct); [Structurae](https://structurae.net/structures/wiesen-viaduct)
- Landwasser Viaduct (1901-02): 65 m high, six 20 m arches, ~136 m (142 m including the hillside viaduct); masonry, with steel used only as temporary lattice erection towers over the three tallest piers — [Graubünden](https://www.graubuenden.ch/en/attractions/buildings/landwasser-viaduct); [ingenieur.de](https://www.ingenieur.de/technik/fachbereiche/bau/wie-ingenieure-den-landwasserviadukt-in-den-fels-setzten/)

**Funiculars and inclined bridges**
- Stoosbahn (2017): 1,740 m long, 744 m height difference, max gradient 110% (47.7°); 261 m on bridges and 559 m in tunnels; two bridges, 115 m (bottom station) and 146 m (top station) — [Stoosbahn technical data via standseilbahnen.ch](https://www.standseilbahnen.ch/?start=188); mageba gives 265 m of bridges and 562 m of tunnels — [mageba reference sheet](https://www.mageba-group.com/cz/data/docs/en_CZ/51169/Refsheet-Stossbahn-ch-en.pdf)
- Stoosbahn upper bridge: steel, 146 m long, inclined at 11 degrees — [Amberg report](https://amberggroup.com/fileadmin/user_upload/amberg-engineering/news/Bericht_Stoosbahn.pdf) (search extract); VTK gives 150 m for the bridge over the mountain stream before the top station — [VTK nr 166](https://www.vtk-uct.ch/media/66995/nr-166-seite-38-40.pdf)
- Stoosbahn bearings: 36 mageba LASTO-BLOCK Type E elastomeric *sliding* bearings, vertical capacity 100-330 kN each, with a vulcanised top steel plate holding a recessed PTFE sheet; sliding bearings chosen "due to the very limited space available and to keep the transmitted forces as low as possible" — [mageba reference sheet](https://www.mageba-group.com/cz/data/docs/en_CZ/51169/Refsheet-Stossbahn-ch-en.pdf)
- Gelmerbahn: max gradient 106% (~47°), track ~1,028 m long, 448 m climb, 1 m gauge, single winch-hauled car; no steel viaduct on the line itself was documented (the 70 m-high span nearby is a pedestrian suspension bridge) — [Wikipedia](https://en.wikipedia.org/wiki/Gelmer_Funicular); [Grimselwelt](https://grimselwelt.ch/grimsel-experience/transport-lifts/gelmer-funicular/)

### Inferences
- Transrapid 31 m / 2.15 m gives span/depth ≈ 14.4 for a steel box guideway designed for ~L/5000-L/8000 live-load deflection. A heavier launch sled (hundreds of tonnes versus a ~50-60 t maglev section) would push depth up or span down; a 25-30 m span with 2.5-3 m deep steel box is a plausible modelling starting point.
- Goteik is a good visual template for a steel trestle crossing: alternating 12 m tower bays and 37 m deck-truss spans, so tower bay : open span ≈ 1 : 3.
- Kinzua's tallest tower base (59 m) against 92 m height gives base width ≈ 0.64 x height across the track direction for a narrow single-track trestle.
- The Stoosbahn shows that a 47° funicular avoids long bridges on the steep face (it tunnels instead) and uses bridges only where the slope eases (11° on the 146 m bridge). A launch track on a steep face would likely do the same: bridges over valley notches, cuttings and tunnels through spurs.

### Gaps
- No primary data found for Niesenbahn steel structures, Salginatobel (a 90 m concrete arch by Maillart, recalled, not verified this session), or any Chuo Shinkansen steel bridge.
- Transrapid plate thicknesses, steel beam weight per metre, and functional-component tolerances were not retrieved (FRA report DOT/FRA/ORD-90/09 Table 3-2 returned HTTP 403).

## 3. Typical span lengths, truss depths, panel lengths, member sections, bracing, deck/walkway

### Takeaway
For railway trusses, depth is typically 1/6 to 1/10 of span for simple spans, with long modern continuous
trusses down to about 1/14; panels are kept constant and roughly 6-15 m (historic rule: unbraced panel
≤ 6.1 m / 20 ft). Girders run deeper ratios (L/15-L/20 is common practice but was not confirmed from a
primary source this session). Warren is cheapest for shorter spans.

### Cited Findings
- Economic truss depth depends on live load; Warren trusses are more economical than Pratt or Howe for shorter spans; a constant panel length is usually preferred for deck economy; Indian bridge rules cap truss depth at 3 x the spacing between main girders — [NIT Srinagar / IIT Madras course text, "Truss bridges"](https://nitsri.ac.in/Department/Civil%20Engineering/7_truss_bridges.pdf)
- Bridge design text (secondary copy, garbled extract): truss depth 1/6-1/10 of span (highway); panel length 1/5-1/10 of span for rail — [Scribd "Truss Bridge"](https://www.scribd.com/document/591913471/Truss-Bridge-1)
- 1949 thesis on a 61 m (200 ft) through railway Warren truss: depth ratio about 0.16 (≈ L/6.25), cites a 0.10 minimum, and a specification limiting unbraced panel length to 6.1 m (20 ft) — [Michigan State thesis](https://d.lib.msu.edu/etd/18198/OBJ/download)
- Illustrative 61 m Warren truss: 7.6 m depth (L/8), 10 panels of 6.1 m — [steelcalculator reference](https://steelcalculator.pages.dev/reference/steel-truss-bridge/) (secondary)
- Modern long truss: 181 m (594 ft) simple-span parallel-chord Warren truss with 12.8 m (42 ft) depth ≈ L/14; continuous variant with 15.1 m (49.5 ft) panels — [AISC Modern Steel Construction, Oct 1997](https://www.aisc.org/globalassets/modern-steel/archives/1997/10/1997v10_high_strength.pdf)
- Mala Rijeka continuous through truss: end spans 81.2 m, main span 150.8 m — [Structurae](https://structurae.net/en/structures/mala-rijeka-viaduct)

### Inferences
- Modelling defaults for a guideway truss: Warren with verticals, constant panel 5-8 m (matching sled support / stator module length), depth L/8-L/10 for 40-80 m spans; closed box chords (welded, roughly 0.6-1.0 m square) and H/I diagonals; top and bottom lateral bracing (K or X) in every panel plus sway frames or portal frames at every 2nd-3rd panel and full portals at the ends. These are standard practice inferences, not sourced dimensions.
- Deck: for a precision rail, the deck should be a steel orthotropic or concrete slab plate, continuous over the floor beams, with a 0.75-1.0 m service walkway each side (Rail Baltica asks 0.75 m access to bearings).

### Gaps
- No primary source (AREMA Manual Ch. 15, UIC 702/776) was reached for definitive railway span/depth ratios for plate and box girders; the L/15-L/20 girder figure in the brief is unverified this session.

## 4. Tall pier designs: steel trestle towers vs concrete piers, height/base scaling, rock footings, stepped piers under an inclined deck

### Takeaway
Two families: battered four-leg steel lattice towers (Kinzua, Goteik, to ~92-102 m) on small masonry or
concrete footings anchored by bolts, and massive concrete piers (Mala Rijeka to 137.5 m, Garabit masonry
to 89.6 m). Trestle towers are cheap and light but their anchorages are a known failure point; concrete
piers give the stiffness a precision guideway needs.

### Cited Findings
- Kinzua 1882: towers of four wrought-iron Phoenix-column legs, tallest base 59 m for 92 m height; 110 sandstone masonry piers as footings — [Wikipedia](https://en.wikipedia.org/wiki/Kinzua_Bridge)
- Kinzua 1900: towers bolted to concrete anchor blocks with bolts reused from 1882 that "should have been replaced" (relevant to the 2003 collapse) — [Wikipedia](https://en.wikipedia.org/wiki/Kinzua_Bridge)
- Goteik: tower 12 m long along the track, double tower 24 m, height 102 m at the tallest — [Wikipedia](https://en.wikipedia.org/wiki/Goteik_viaduct)
- Mala Rijeka: reinforced concrete piers, max 137.5 m; the largest of the four has a base "bigger than a tennis court" (~24 x 11 m by inference) — [Structurae](https://structurae.net/en/structures/mala-rijeka-viaduct); [Wikipedia](https://en.wikipedia.org/wiki/Mala_Rijeka_Viaduct)
- Garabit: five piers, highest 89.64 m — [Grace's Guide](https://gracesguide.co.uk/Garabit_Viaduct)
- Landwasser: piers founded directly in rock, erected with temporary iron lattice towers and lifts instead of timber falsework — [ingenieur.de](https://www.ingenieur.de/technik/fachbereiche/bau/wie-ingenieure-den-landwasserviadukt-in-den-fels-setzten/)

### Inferences
- Trestle tower geometry for modelling: four legs battered about 1:6 in the transverse direction (Kinzua-like base ≈ 0.6 x height on the tallest), less or no batter along the track, X-bracing in storeys of 8-12 m with horizontal struts at each storey, and a 12 m long tower bay with a deck truss between towers.
- On a slope, footings step down the hillside: each leg sits on its own concrete plinth cut into rock with rock anchors, and the uphill legs are shorter than the downhill legs. With an inclined deck, successive piers differ in height by (span x tan(track angle)) minus the ground drop. For a 30 m span on a 20° track that is about 10.9 m per span before terrain is accounted for.
- For a launch guideway, concrete or steel box piers are preferable to open trestles because longitudinal launch reaction forces (a sled accelerating at several g produces large drag on the stator) must be taken into fixed piers or abutments, and trestle towers are weak longitudinally unless braced along the track (Goteik's 12 m tower bays are such longitudinal bracing).

### Gaps
- No sourced pier height-to-base scaling rule for concrete piers, nor footing details on steep rock beyond Landwasser's direct rock founding.

## 5. Thermal expansion joints, bearings, and continuous precision rail across joints

### Takeaway
Modern practice minimises joints (integral or continuous decks) and handles rail-deck interaction with
rail expansion devices where the deck expansion length is long. Sliding PTFE bearings take longitudinal
movement; fixed bearings or integral connections take braking/launch forces. Track discontinuities near
deck ends require stiffer decks (L/1200 at Rail Baltica).

### Cited Findings
- Deck-end rotation near expansion devices or other track discontinuities within 3 m of a deck end controlled by limiting deck deflection to L/1200; RSI modelled per EN 1991-2 6.5.4.4 with u0 = 2 mm (ballast) / 0.5 mm (slab track) — [Rail Baltica guide](https://www.railbaltica.org/wp-content/uploads/2025/09/RBDG-MAN-017-0113_RailwaySubstructurePart3-BridgesOverpassesTunnelsAndSimilarStructures.pdf)
- Rail Baltica: braking and acceleration considered on both tracks in the same direction (EN 1991-2 6.5.3(9)P); expansion joints on ballasted track must not trap ballast — [Rail Baltica guide](https://www.railbaltica.org/wp-content/uploads/2025/09/RBDG-MAN-017-0113_RailwaySubstructurePart3-BridgesOverpassesTunnelsAndSimilarStructures.pdf)
- Railway bridges have been built with maximum free expansion lengths of just over 1,100 m using rail expansion devices — [Univ. Cantabria SUMLab study](https://sumlab.unican.es/publicaciones/rail-expansion-devices-and-maximum-dilation-length-in-railway-bridges-an-experimental-study/)
- Rail expansion joint products exist with movable stock rails for long bridge expansion — [voestalpine](https://voestalpine.com/railway-systems/en/products/rail-expansion-joint-with-movable-stock-rail); expansion devices are standardised in EN 13232-8 — [BSI](https://knowledge.bsigroup.com/products/railway-applications-track-switches-and-crossings-for-vignole-rails-expansion-devices)
- Stoosbahn inclined steel bridges sit on 36 elastomeric sliding bearings with PTFE (100-330 kN each) — [mageba](https://www.mageba-group.com/cz/data/docs/en_CZ/51169/Refsheet-Stossbahn-ch-en.pdf)
- Transrapid steel guideways were the subject of a dedicated thermal-effects study (thermal gradients bow steel beams and disturb the gap-controlled maglev) — [UT Austin thesis](https://repositories.lib.utexas.edu/server/api/core/bitstreams/3871a293-95ff-4f47-bba2-17938b2e4faa/content) (title/search extract only)
- Viaur's central arch flexes with temperature and wind — [SNCF](https://www.groupe-sncf.com/en/group/history-archives/viaur-viaduct-historical-monument)

### Inferences
- On an inclined deck, gravity adds a downslope component (deck weight x sin θ) to every bearing. At Stoos (11°) that is about 19% of the dead load acting downslope, so sliding bearings need a fixed point (anchored pier or abutment, usually at the lower end or an intermediate fixed pier) that takes the full downslope plus braking/launch force. For a launch track, the fixed point would logically be at each segment's downhill end or at a mid-length anchor pier.
- For a precision launch rail, expect short deck segments (e.g. 30-60 m expansion lengths) between fixed points, finger-type joints with stator sections bridged by sliding overlap pieces, and beam-end rotation held very small. Transrapid's approach (short single/double-span beams individually adjustable on bearings) is the closest precedent.

### Gaps
- EN 1991-2 6.5.4 numeric limits (maximum expansion length without rail expansion device, often recalled as 60 m for steel and 90 m for concrete; deck-end longitudinal displacement under braking, often recalled as 5 mm; additional rail stress limits 72/92 MPa) were not retrieved from the code text. Verify before quoting.
- No source on how Transrapid stator packs bridge beam joints (gap width, joint offset tolerance).

## 6. Modular construction: segment lengths, transport up a mountain, launching on a slope, cable cranes

### Takeaway
Incremental launching works on gentle gradients only (documented downhill launches at -2.8% and 4%,
both needing dedicated braking systems), and VSL advises setting the launch yard at the lower abutment so
the deck is pushed uphill with no braking gear. On steep mountain faces, historic and modern practice
erects tower by tower from the deck itself (Kinzua traveller cranes), uses temporary lattice towers and
lifts (Landwasser), or brings large mobile cranes to accessible ends (Stoos).

### Cited Findings
- Cayirköy Viaduct (Turkey): decks launched downhill on a -2.8% slope because of space near a tunnel; braking system worked both uphill and downhill by preloading launching and braking strands; at some stages the deck was blocked on fixed piers with high-friction plates — [Freyssinet case study](https://freyssinet.com/case-study/cayirkoy-viaduct-erection-with-incremental-launching)
- Steel box viaduct launched downhill on a 4% slope with combined braking and pulling units; brakes anchored to a temporary "end-block" at the end of the launch yard — [Bridgeweb, "Winning by a nose"](https://www.bridgeweb.com/Winning-by-a-nose/9182)
- Typically two braking systems: one during launching and an auxiliary system engaged at the end of each stage — [ASBI webinar, April 2023](https://asbi-assoc.org/wp-content/uploads/2023/07/ASBI-Webinar-April-2023-Incremental-Launching.pdf)
- VSL (1977): with a longitudinal gradient it is preferable to put the casting/launch yard behind the lower abutment so no braking equipment is needed — [VSL Incremental Launching Method, Scribd copy](https://www.scribd.com/doc/59335199/PT-Incremental-Launching-Method)
- Kinzua 1882: no scaffolding; a gin pole built the first tower, then a travelling crane on top of it built the next, repeated; 94 working days, crew of 40. Kinzua 1900: two timber Howe-truss travellers 55 m (180 ft) long, 4.9 m (16 ft) deep, each carried by a pair of old towers; one tower plus adjoining spans per week; crew 100-150 — [Wikipedia](https://en.wikipedia.org/wiki/Kinzua_Bridge)
- Landwasser: temporary slender iron lattice towers over the three tallest piers, piers raised using lifts, no timber falsework — [ingenieur.de](https://www.ingenieur.de/technik/fachbereiche/bau/wie-ingenieure-den-landwasserviadukt-in-den-fels-setzten/)
- Stoosbahn: one of Switzerland's largest mobile (tyre) cranes erected the steel girders at the valley station; the contractor Vetsch-Klosters built slope stabilisation, both bridges and the whole track bed — [VTK nr 167](https://www.vtk-uct.ch/media/67085/60-61-eine-technische-meisterleistung-nr-167.pdf) (search extract)
- Shanghai maglev precast hybrid girders were made in 12.4 m and 21.7-24.8 m units (factory-made, transported, then set on piers) — [Promet/Traffic paper](https://traffic.fpz.hr/index.php/PROMTT/article/download/877/728) (search extract)

### Inferences
- A launch track at tens of degrees cannot be incrementally launched (practice tops out around 4-5%). The plausible concept is a "cable crane plus travelling erector" sequence: material cable crane (blondin) spanning the ravine delivers 6-25 m steel segments; a deck-mounted traveller (Kinzua method) builds tower/pier and span forward uphill; piers cast in place in rock pockets.
- Transportable segment size is set by road and helicopter/cable crane limits. Road transport typically caps segments at about 3-4.5 m wide and 25-30 m long; heavy-lift helicopters lift a few tonnes to roughly 10-20 t. These are general practice figures, not sourced this session.
- Modelling cue: show bolted field splices every 6-12 m on truss chords, temporary braking blocks at fixed piers, and a cable crane head-mast at the top station.

### Gaps
- No source found describing incremental launching on gradients steeper than 4%, nor documented cable-crane erection weights for Swiss funicular bridges.
- No primary data on helicopter lift capacities or Swiss road transport segment limits was retrieved.
