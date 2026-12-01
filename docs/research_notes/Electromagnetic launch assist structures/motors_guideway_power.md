# Electromagnetic launch track hardware: motors, guideway/levitation, power, and track-side equipment

Scope: physical hardware of a linear-motor launch track (sled/carrier accelerating a rocket up a mountainside ramp), for a realistic 3D concept model. SI units first, original units in brackets where the source used imperial.

Source-quality note: several primary PDFs (DTIC HHSTT Design Manual ADA446998, GlobalSecurity EMALS page, Holloman af.mil fact sheets, PCI 2002 Transrapid paper) refused automated download (HTTP 403/404). Figures attributed to them below come from search-engine extracts of those pages, and are flagged "(search extract)". Figures marked "(read in full)" were read from the extracted document text.

---

## 1. LSM vs LIM: which motor, what the stator looks like, where it mounts, segment length, block switching

### Takeaway
Long-track, high-speed launch concepts (NASA MagLifter) and every high-speed maglev (Transrapid, SCMaglev) use a **long-stator linear synchronous motor (LSM)**: the powered winding is in the track, the vehicle carries magnets, and only the block of track under the vehicle is energized. EMALS is described as a double-sided linear motor with vertical stators either side of a central shuttle blade; sources disagree on whether it is an LSM or an LIM (General Atomics / 1995 IEEE papers describe an LSM; Wikipedia calls it an LIM).

### Cited Findings
- **MagLifter (NASA, Mankins 1994)**: the track is a linear synchronous motor; reference concept is a superconducting maglev "catapult" with reusable Accelerator-Carrier Vehicles (ACVs) that may be "ganged" for larger launch vehicles, carrying "cradles" that support and release the vehicle (read in full) — [Mankins, AIAA 94-2726](https://upload.wikimedia.org/wikipedia/commons/5/58/Maglifter_Mankins.pdf)
- **MagLifter geometry**: reference concept has an accelerator of approx. **2.5 miles (~4.0 km) in a tunnel inside a mountain**, plus an External Guideway Support System on the mountain side for the **decelerator, approx. 0.5–1.0 mile (0.8–1.6 km)**; the paper leaves open (a) trestle on the mountain exterior, (b) a cut in the mountainside, or (c) a tunnel; total "on the order of 3–5 miles of guideway" (read in full) — [Mankins 1994](https://upload.wikimedia.org/wikipedia/commons/5/58/Maglifter_Mankins.pdf)
- **MagLifter performance**: about 300 m/s assist; vehicle leaves the end of the guideway at **600 mph (~268 m/s)** at **45–55° from horizontal**; acceleration lasts approximately **30 s**; launch site assumed at 10,000 ft (3,050 m) altitude; a tunnel exit may use a "burstable" membrane (read in full) — [Mankins 1994](https://upload.wikimedia.org/wikipedia/commons/5/58/Maglifter_Mankins.pdf)
- **Transrapid long stator**: the vehicle wraps around a T-shaped guideway; guidance rails on the outer edges; **levitation and propulsion stator packs mounted underneath** the guideway cantilevers; vehicle magnets are attracted up to the stator packs (which double as the levitation reaction rail), nominal gap **8 mm** (TR07) (read in full) — [FRA/USACE Technical Assessment of Maglev System Concepts](https://rosap.ntl.bts.gov/view/dot/42287/dot_42287_DS1.pdf)
- **Transrapid stator pack length 1,032 mm**; standard Shanghai elevated span = 24 × 1,032 mm = **24,768 mm**; stator packs hang from the underside of each cantilever of a trapezoidal box beam (search extract) — [Budell & Tanger, PCI Concrete Bridge Conference 2002](https://www.pci.org/PCI_Docs/Papers/2002/Transrapid-Maglev-Guideway-and-Shanghai-Project-Development.pdf); [Transrapid Shanghai construction paper](https://www.researchgate.net/publication/295127190_Transrapid_Shanghai_Construction_of_the_first_commercial_operational_line/fulltext/5853e87e08ae0c0f3224ef30/Transrapid-Shanghai-Construction-of-the-first-commercial-operational-line.pdf)
- **TR07 LSM electrical**: motor current limit **1,200 A per LSM**, frequency-converter output transformer rating **7.2 MVA per LSM** (Emsland test track); TR07 short pole pitch means **255 Hz** at top speed vs <100 Hz for US superconducting concepts (read in full) — [Technical Assessment of Maglev System Concepts](https://rosap.ntl.bts.gov/view/dot/42287/dot_42287_DS1.pdf)
- **Block lengths (US NMI designs)**: Grumman SCD (iron-core LSM, 40 mm gap): "LSM blocklengths are typically 1000 m and are center-fed in 500-m segments. Converter station blocklengths are 4000 m with cables feeding each 1000-m block." Other evaluated designs: "Typical LSM blocklengths of 500 m, in conjunction with feeder cables for 4-km inverter spacing"; another "Typical LSM blocklengths of 2 km, longer blocks require power-factor correction" (read in full) — [Technical Assessment of Maglev System Concepts](https://rosap.ntl.bts.gov/view/dot/42287/dot_42287_DS1.pdf)
- **Locally commutated LSM (Foster-Miller)**: individual H-bridge inverters along the wayside energize propulsion coils one at a time as vehicle magnets line up; block length = one consist length; projected 91% efficiency; DC distribution along the guideway, with inverters "adjacent to guideway" which "requires real estate for inverters" (read in full) — [Technical Assessment](https://rosap.ntl.bts.gov/view/dot/42287/dot_42287_DS1.pdf)
- **Bechtel concept**: air-core LSM windings on box-beam sidewalls, sidewall air gap ~0.10 m, six-phase, one winding set on the upper sidewall and one on the lower (read in full) — [Technical Assessment](https://rosap.ntl.bts.gov/view/dot/42287/dot_42287_DS1.pdf)
- **Long-stator section length, general**: typically 500–2,000 m, chosen for losses and propulsion reasons (search extract) — [Kircher, Transportation Systems and Technology](https://journals.eco-vector.com/transsyst/article/view/10192)
- **Switching principle**: substations switch power only to the section the vehicle is in; others stay de-energized; section switches connect three-phase power to the stator (search extract) — [Cal State maglev survey](https://scholarworks.calstate.edu/downloads/tb09jc985); SCMaglev: propulsion coils are grouped in series into winding sections and "only those sections carrying the train are powered through the feeding section switchgears" (read in full) — [Przegląd Elektrotechniczny 2025/6](https://archiwum.pe.org.pl/articles/2025/6/5.pdf)
- **EMALS motor**: "dual, vertical-stator linear synchronous" motor, **0.640 m stator segments, 298 segments (149 per side), 24 slots per segment** (= 8 poles, 8 cm pole pitch per the extract) (search extract) — [GlobalSecurity EMALS](https://www.globalsecurity.org/military/systems/ship/systems/emals.htm). Contradicted on motor type by [Wikipedia EMALS](https://en.wikipedia.org/wiki/Electromagnetic_Aircraft_Launch_System) which says "linear induction motor", ~**300 ft (91 m)** long, only coils around the carriage energized at a time, Hall-effect sensors on the track for closed-loop thrust control.
- A 3D-modelling paper of an EMALS double-sided LSM uses a stator unit of 231 cm and 18 slots, i.e. a different/simplified model (search extract) — [academia.edu, 3D Modeling of Double Sided LSM for EMALS](https://www.academia.edu/34777481/3D_Modeling_of_Double_Sided_Linear_Synchronous_Motor_for_EMALS)

### Inferences
- For the model: an LSM long-stator track has **no visible "third rail" motor on top**; the stator is laminated iron packs (Transrapid style, under the beam overhangs) or flat epoxy-potted aluminium coil panels on vertical sidewalls (SCMaglev/EMALS style). For an uphill rocket catapult, a **U-trough with stator/coil panels on both inner sidewalls and a central keel/blade on the carrier** (EMALS/SCMaglev hybrid) is the most consistent with the studies.
- Visible rhythm along the track: stator packs every ~1.03 m (Transrapid) or 0.64 m segments (EMALS); motor block/feed points every 0.5–2 km, each with a section-switch cabinet beside the track.
- MagLifter's 4 km accelerator at ~300 m/s implies an average acceleration of only ~1.1 g (v²/2L = 300²/8,000 ≈ 11 m/s²), consistent with its stated ~30 s burn.

### Gaps
- No primary EMALS drawing of the trough/cover dimensions was retrievable (the 1995 Doyle et al. IEEE paper is paywalled). The LSM vs LIM conflict for EMALS is unresolved in accessible sources.
- Transrapid stator pack cross-section dimensions and mass were not found in readable text.

---

## 2. Levitation and guidance: wheels vs EMS vs EDS vs Inductrack; guideway cross-sections

### Takeaway
Transrapid (EMS) runs on a ~2.8 m wide T-shaped beam the vehicle wraps around, with a 10 mm magnetic gap and millimetre tolerances. SCMaglev (EDS) runs in a concrete U-trough with ground coils on both sidewalls, levitates ~100 mm above the floor once above ~150 km/h, and needs rubber wheels below that. Holloman's maglev sled uses passive split copper rails in a concrete beam, a simple EDS with no powered track.

### Cited Findings
**Transrapid (EMS)**
- Guideway specs (citing US DOT 1990): pier height 5 m typical, max 40 m [16.4 ft, max 131.2 ft]; section length 25 m typical, max 37 m [82.0 ft, max 121.4 ft]; **guideway width 2.80 m [9.2 ft]**; guideway (girder) weight **90–120 t**; built of three parts: underground piling, an A-shaped concrete support (pier), and a prefabricated triangular/trapezoidal concrete or steel girder (read in full, OCR-garbled) — [Transrapid paper, California High Speed Rail Series (escholarship)](https://escholarship.org/content/qt6ds64496/qt6ds64496_noSplash_a2591d6170c7c0846707ea03eee226fd.pdf)
- Track gauge (outside distance between guidance rails) **2,800 mm ±2 mm**; air gap at all speeds **10 mm ±2 mm [0.39 ±0.08 in]**; component step tolerances between girders on the order of **0.6–1 mm** (gliding plane, guidance rail, stator pack); minimum vertical-curve and horizontal radii e.g. 1,000 m horizontal at 200 km/h, 6,530 m horizontal at 500 km/h (read in full, OCR-garbled) — [escholarship Transrapid paper](https://escholarship.org/content/qt6ds64496/qt6ds64496_noSplash_a2591d6170c7c0846707ea03eee226fd.pdf)
- TR07 girder cross-sections drawn for **24.82 m, 31.03 m and 37.24 m spans**; post-tensioned with 36 mm Dywidag bars in the web (6 total) and 32 mm bars in the flange; natural frequency ≈ 6.0 Hz; TR07 transverse steel 14 mm bars at 170 mm centres (read in full) — [Technical Assessment](https://rosap.ntl.bts.gov/view/dot/42287/dot_42287_DS1.pdf)
- Beam types (PCI): Type I double-span, **62 m long, 2 m deep**; Type II **25 m, 1 m deep**; Type III **6.2 m, 0.4 m deep** (at-grade/plate) (search extract) — [PCI 2002](https://www.pci.org/PCI_Docs/Papers/2002/Transrapid-Maglev-Guideway-and-Shanghai-Project-Development.pdf); concrete Transrapid girders need walls ≥30–40 cm (search extract) — [US6554199B1](https://patents.google.com/patent/US6554199B1/en)
- Components bolted to the beam: guidance rails, slide (gliding) rails, stator packs, motor windings, power rails, **vehicle location reference flags**; 18 beam types tested at Emsland since 1984; steel bending switches 78 m/300 t (100 km/h) and 148 m/600 t (200 km/h), rack-and-pinion drives on every second support (read in full) — [monorails.org Transrapid guideway](https://www.monorails.org/tMspages/TPTRguid.html)
- TR07 vehicle section 25.5 m long, 3.92 m high, 3.7 m wide (read in full) — [Technical Assessment](https://rosap.ntl.bts.gov/view/dot/42287/dot_42287_DS1.pdf)
- Ride-comfort / safety guideway tolerance limits tabulated as 1–3 mm / 5–6 mm across systems (read in full) — [Technical Assessment](https://rosap.ntl.bts.gov/view/dot/42287/dot_42287_DS1.pdf)
- Shanghai: gap between vehicle and track "always 10 mm"; single-sided LSM; lateral guidance magnets with controlled gap (read in full) — [Przegląd Elektrotechniczny 2025](https://archiwum.pe.org.pl/articles/2025/6/5.pdf)

**SCMaglev / Yamanashi (EDS)**
- Propulsion coils and levitation-guidance coils are attached to the **concrete sidewalls** of the guideway; all ground coils are aluminium conductors in epoxy/polyester resin; **propulsion coils ≈ 1.42 × 0.6 m**; **figure-8 null-flux levitation/guidance coils ≈ 0.9 × 0.9 m**, mounted on the surface of the three-phase two-layer propulsion winding; opposite-side guidance coils cross-connected under the track (read in full) — [Przegląd Elektrotechniczny 2025/6](https://archiwum.pe.org.pl/articles/2025/6/5.pdf)
- Air gap between sidewall and on-board SC magnets **≈ 150 mm** ("climate of Japan requires large air gap") (read in full) — [same](https://archiwum.pe.org.pl/articles/2025/6/5.pdf)
- Lift-off at **150 km/h**, then rides **100 mm** above the guideway; rubber wheels below that speed (read in full) — [Wikipedia SCMaglev](https://en.wikipedia.org/wiki/SCMaglev)
- Yamanashi line: 42.8 km total, of which **34.6 km tunnel, 8.2 km elevated**; max gradient **4%**; min curve radius 8 km; **5.8 m between adjacent guideway centres** on double track; 2 substations (read in full) — [Przegląd Elektrotechniczny 2025](https://archiwum.pe.org.pl/articles/2025/6/5.pdf)
- Yamanashi guideways were built three ways: panel method (coils on precast panels fixed after sidewalls are cast), beam method, direct-attachment (search extract) — [Scribd: Maglev Guideway Construction (Yamanashi)](https://www.scribd.com/document/7535919/Maglev-Guideway-Construction-Yamanashi-Maglev-Test-Line)
- Older EDS test data: null-flux coil pitch 0.45 m, coil length 0.35 m, propulsion coil length 0.3364 m, 12 null-flux coils per SC magnet (search extract; not confirmed to be Yamanashi production values) — [Argonne, Passive Damping in EDS Maglev, Maglev 2002](https://publications.anl.gov/anlpubs/2002/05/43016.pdf)
- US EDS concepts: Foster-Miller U-guideway = two parallel post-tensioned concrete beams joined by precast diaphragms, FRP (non-magnetic) upper post-tensioning rods because of high fields; Bechtel box beam with laminated aluminium ladder on sidewalls and FRP rebar in the upper box (read in full) — [Technical Assessment](https://rosap.ntl.bts.gov/view/dot/42287/dot_42287_DS1.pdf)

**Wheels / slippers**: see section 3 (Holloman).

### Inferences
- For a rocket sled on a slope, EMS (Transrapid) needs ±2 mm alignment over tens of km and an active gap controller; EDS (SCMaglev/Holloman type) tolerates a 100–150 mm gap and is passive above lift-off speed, which is why MagLifter specifies superconducting EDS. A model trough would show: concrete U-section, sidewalls lined with rows of square-ish dark epoxy coil panels (~0.9 m pitch), a floor with landing/support skid strips or wheel tracks for low speed.
- Non-magnetic reinforcement (FRP, stainless) is used in concrete near the coils; colour/texture of the trough can stay plain grey concrete.

### Gaps
- No readable primary source gave the overall SCMaglev U-trough inner width, sidewall height or floor thickness. (Commonly quoted values were not confirmed, so none are given here.)
- Inductrack: no hardware dimensions gathered within budget.

---

## 3. Real sled and test tracks: Holloman, Holloman maglev, Sandia, Chinese lines, Hyperloop

### Takeaway
Holloman uses heavy crane rail (84.9 kg/m) at 2,134 mm gauge on a continuous concrete girder, aligned to 0.64 mm; sleds ride on steel "slippers" that clamp loosely around the rail head. Its maglev upgrade is a separate concrete beam with embedded copper rails in 4.1 m sections. Datong is a 2 km low-vacuum tube; Hyperloop One's DevLoop is a 500 m, 3.3 m diameter steel tube.

### Cited Findings
**Holloman High Speed Test Track (HHSTT)**
- Rails: heavy-duty **crane rail, 171 lb/yd (84.9 kg/m)**, all three rails; alignment within **0.025 in (0.64 mm)** of a reference line between rail tiedowns (search extract) — [Wikipedia HHSTT](https://en.wikipedia.org/wiki/Holloman_High_Speed_Test_Track)
- Gauge: A and B rails **84 in (2,134 mm) centre to centre**, ~50,788 ft (15.48 km) long; third (C) rail **26–26.3 in (660–668 mm)** east of B rail forming a narrow-gauge track, ~20,200 ft (6.16 km) (search extract) — [846th Test Squadron fact sheet](https://www.holloman.af.mil/About/Fact-Sheets/Display/Article/317306/846th-test-squadron/); [Wikipedia HHSTT](https://en.wikipedia.org/wiki/Holloman_High_Speed_Test_Track)
- Rails sit on a continuous concrete foundation "the girder" (search extract) — [Wikipedia HHSTT](https://en.wikipedia.org/wiki/Holloman_High_Speed_Test_Track)
- Sled slippers carry vertical loads to the rail; the 2005 HHSTT Design Manual has dual-rail and narrow-gauge slipper sections (search extract) — [HHSTT Design Manual, DTIC ADA446998](https://apps.dtic.mil/sti/pdfs/ADA446998.pdf)
- Original 1950s tolerance: 1 in per 100 ft (search extract) — [Origin and Operation of the First Holloman Track, DTIC ADA323573](https://apps.dtic.mil/sti/tr/pdf/ADA323573.pdf)
- Water braking via a scoop on the sled into a water trough between the rails (search extract) — [arXiv 2411.18939](https://arxiv.org/pdf/2411.18939)

**Holloman maglev (HHSMTT)**
- Two superconducting racetrack magnets on a rocket sled (sled ~136 kg without magnets/motors; each wingbox with magnet ~54.4 kg); passive copper rails in a concrete guideway give levitation plus heave/sway restoring force; 6 flights to April 2008, peak **673 km/h (418 mph)**; baseline goal Mach 9 / 3,000 m/s (read in full) — [Hsu et al., Status of the Magnetic Levitation Upgrade to HHSTT, Maglev 2008](http://www.maglev.ir/eng/documents/papers/conferences/maglev2008/topic1/IMT_CP_M2008_T1_8.pdf)
- Guideway: **173 sections, each ~4.1 m (13.4 ft)** (≈ 710 m total); two pairs of split copper rails, one pair each side of the magnet; **copper rail 140 mm (5.5 in) wide × 9.5 mm (0.375 in) thick, 75 mm (3 in) gap between upper and lower rail**; joints bridged with copper plates; beams of **steel-fibre-reinforced concrete**; sensors: 6 laser position sensors, pick-up coils, accelerometers, Hall probes (read in full) — [Hsu et al. 2008](http://www.maglev.ir/eng/documents/papers/conferences/maglev2008/topic1/IMT_CP_M2008_T1_8.pdf)
- Earlier tests ran on 60 m and 350 m guideways; Test 3 reached 245 mph (search extract) — [846TS MAGLEV fact sheet](https://www.holloman.af.mil/About/Fact-Sheets/Display/Article/317343/846ts-magnetic-levitation-maglev-sled-track-capability/). Wikipedia lists the maglev track as ~2,100 ft (640 m) (search extract) — [Wikipedia Rocket sled](https://en.wikipedia.org/wiki/Rocket_sled)

**Chinese high-speed maglev / Datong**
- CASIC "T-Flight": **2 km low-vacuum tube** test section in Yanggao County, Datong, Shanxi; superconducting maglev reported >623 km/h (2023), sources disagree whether that run was in vacuum; phase 2 plans a ~60 km line for 1,000 km/h (search extract) — [New Atlas](https://newatlas.com/transport/china-vacuum-maglev/); [Global Construction Review](https://www.globalconstructionreview.com/chinese-group-claims-new-hyperloop-speed-record/)

**Hyperloop**
- Hyperloop One DevLoop (Nevada, 2017): **~500 m long, 3.3 m tube diameter**, structure >1,000,000 kg (search extract) — [The Engineer](https://www.theengineer.co.uk/hyperloop-one-reveals-devloop-and-gulf-plans); [Live Science](https://www.livescience.com/58163-hyperloop-one-first-test-track-photos.html)

### Inferences
- A wheeled/slipper option for the model: two crane rails at ~2.13 m gauge on a continuous concrete girder, rail head ~100 mm class (171 lb crane rail), anchored by tiedown bolts; slippers are steel C-shaped shoes hooked under the rail head.
- The Holloman maglev beam shows that a passive EDS guideway can be very small: a precast slotted concrete beam in ~4 m lengths with copper strips cast into both slot walls.

### Gaps
- HHSTT tiedown spacing, rail head dimensions and slipper dimensions are in the Design Manual, which could not be downloaded.
- Sandia's rocket sled track: no data retrieved.
- Datong line cross-section (tube diameter, track type) and Chinese 600 km/h Transrapid-derivative guideway dimensions: not found.

---

## 4. Power system: energy, peak power, storage, conversion, substations and spacing

### Takeaway
A multi-tonne vehicle at 200–300 m/s needs hundreds of MJ to a few GJ; peak electrical power is hundreds of MW to ~10 GW depending on mass. Every real pulsed system stores energy locally (flywheel motor-generators at EMALS and JET; SMES or capacitors in MagLifter) and then pushes it through power-electronic converters to the active track block. Maglev lines put converter substations every ~4 to 30 km and feed motor blocks by cable.

### Cited Findings
- **MagLifter power**: large-scale system needs "on the order of **10 GW for 20 seconds**"; direct generation from gas turbines (30–50 MW each) "appears clearly prohibitive"; reference concept uses **Superconducting Magnetic Energy Storage (SMES)** charged from the grid (alternatives: high energy-density capacitors); a rocket SSTO launch needs "on the order of **200 GJ**, invested over approximately 60 seconds"; at ~80% efficiency the thermal system must dissipate "approximately **40 GJ (spread over three miles of catapult)**" (read in full) — [Mankins 1994](https://upload.wikimedia.org/wikipedia/commons/5/58/Maglifter_Mankins.pdf)
- MagLifter cost basis: maglev guideway (300+ mph class) **$10–20 M per mile** (1994 dollars) (read in full) — [Mankins 1994](https://upload.wikimedia.org/wikipedia/commons/5/58/Maglifter_Mankins.pdf)
- **EMALS storage**: disk alternators (axial-field permanent-magnet machines with dual stators; rotor disk is the flywheel); charge fully in **45 s**; launch pulse **~2 s**; peak alternator output **81.6 MW**; **121 MJ (33.6 kWh)** extractable per rotor at **6,400 RPM**; speed drops ~25% per launch (read in full) — [Sandia SAND2015-3976](https://www.sandia.gov/ess-ssl/publications/SAND2015-3976.pdf). Four rotors, up to **484 MJ**, 6,400 → 5,205 rpm on a max launch, cycloconverter output, 90% planned conversion efficiency, 45,000 kg aircraft to 240 km/h — [Wikipedia EMALS](https://en.wikipedia.org/wiki/Electromagnetic_Aircraft_Launch_System)
- **JET flywheels**: two flywheel generators, each **~9 m diameter, 775 t**, 225 RPM (3.7 Hz), tip speed ~100 m/s, spun from half to full speed in 540 s by **8.8 MW** motors; each discharges **700 kWh (2.52 GJ)** at **up to 500 MW** in a 20 s pulse; JET pulse needs ~1,000 MW (read in full) — [Sandia SAND2015-3976](https://www.sandia.gov/ess-ssl/publications/SAND2015-3976.pdf)
- **Shanghai Transrapid supply**: two **110 kV substations** (Longyang Road, Pudong Airport); each uses 110/20 kV step-down transformers and two 20 kV/1.2 kV rectifier transformers; **water-cooled PWM converters with 4 kA GTOs**, three converter types matched to acceleration/speed demand (read in full) — [Przegląd Elektrotechniczny 2025](https://archiwum.pe.org.pl/articles/2025/6/5.pdf)
- **Substation spacing**: FRA document gives typical Transrapid substation spacing **10–30 km**, with outputs of 29 MVA and 4 MVA and 700 A phase currents (search extract) — [FRA DOT/FRA/ORD-90/09](https://railroads.dot.gov/sites/fra.dot.gov/files/fra_net/17232/DOTFRAORD-90.09.pdf); contradicted by a survey quoting "up to 50 km" (search extract) — [Cal State survey](https://scholarworks.calstate.edu/downloads/tb09jc985). US designs: inverter spacing **4 km** (read in full) — [Technical Assessment](https://rosap.ntl.bts.gov/view/dot/42287/dot_42287_DS1.pdf)
- Yamanashi: 2 substations for 42.8 km (read in full) — [Przegląd Elektrotechniczny 2025](https://archiwum.pe.org.pl/articles/2025/6/5.pdf)
- TR07 regenerative braking: thrust reversal with excess energy dissipated at a substation (read in full) — [escholarship Transrapid paper](https://escholarship.org/content/qt6ds64496/qt6ds64496_noSplash_a2591d6170c7c0846707ea03eee226fd.pdf)

### Inferences (calculations, not sourced figures)
- Kinetic energy E = ½mv²: 10 t at 250 m/s = 0.31 GJ; 10 t at 300 m/s = 0.45 GJ; 50 t at 300 m/s = 2.25 GJ; 500 t at 300 m/s = 22.5 GJ. Climbing a 3 km ramp at 30° adds mgh = m × 9.81 × 1,500 m (0.15 GJ for 10 t; 7.4 GJ for 500 t). With ~80% motor/converter efficiency, multiply by ~1.25.
- Peak mechanical power = m·a·v at exit speed: 50 t at 3 g (29.4 m/s²) and 300 m/s ≈ 0.44 GW (track length v²/2a ≈ 1.5 km, ~10 s). 500 t at 1.1 g and 300 m/s ≈ 1.6 GW. MagLifter's 10 GW figure therefore implies a launch mass in the low thousands of tonnes or higher g.
- Storage sizing by analogy: one JET flywheel set (~2.5 GJ, 500 MW each) roughly covers a 50 t / 300 m/s launch. A visible "energy plant" for the model could be a hall with several 9 m, 775 t flywheel generators, or rows of EMALS-style ~121 MJ units (dozens needed per GJ), plus converter halls with water-cooled converter cabinets and 110 kV grid connection yard.
- Because a launch track is only a few km long and is used for seconds, all converters can sit in one or two buildings at the base, feeding blocks up the slope by parallel feeder cables in a cable trench, instead of substations spread every 10–30 km.

### Gaps
- No source gave footprint dimensions (m²) of a Transrapid converter substation or EMALS converter room.
- Feeder cable sizes and trench dimensions were not found.

---

## 5. Cooling, sensors, position detection, maintenance walkways, fences/covers

### Takeaway
Position detection on long-stator maglev uses track-mounted reference markers ("location reference flags") read by the vehicle; EMALS uses Hall-effect sensors in the track. Heat is handled by water-cooled converters and, for a launch track, by dissipating tens of GJ along the stator. Few retrievable sources give walkway or fence dimensions.

### Cited Findings
- Transrapid beam carries "vehicle location reference flags" alongside guidance rails, slide rails and stator packs (read in full) — [monorails.org](https://www.monorails.org/tMspages/TPTRguid.html)
- EMALS track has Hall-effect sensors for closed-loop constant tow force; only coils near the carriage are energized (read in full) — [Wikipedia EMALS](https://en.wikipedia.org/wiki/Electromagnetic_Aircraft_Launch_System)
- Shanghai converters are water-cooled (read in full) — [Przegląd Elektrotechniczny 2025](https://archiwum.pe.org.pl/articles/2025/6/5.pdf)
- MagLifter heat load ~40 GJ over three miles of catapult per SSTO launch (read in full) — [Mankins 1994](https://upload.wikimedia.org/wikipedia/commons/5/58/Maglifter_Mankins.pdf)
- Holloman maglev sled instrumentation: 6 laser sensors for sled position, pick-up coils, accelerometers, Hall probes; magnets charged and cooled through retractable umbilicals (fill bayonets, MultiLam quick disconnects) before flight (read in full) — [Hsu et al. 2008](http://www.maglev.ir/eng/documents/papers/conferences/maglev2008/topic1/IMT_CP_M2008_T1_8.pdf)
- SCMaglev regulations cover magnetic fields from feeder lines, SC magnets, levitation coils, propulsion coils and power-supply rails (search extract) — [JR Central environmental assessment](https://company.jr-central.co.jp/chuoshinkansen/assessment/document/kanagawa/_pdf/eis1_kanagawas51-15.pdf)
- Transrapid field at 2 m from guideway and vehicle measured equal to Earth's field (read in full) — [escholarship Transrapid paper](https://escholarship.org/content/qt6ds64496/qt6ds64496_noSplash_a2591d6170c7c0846707ea03eee226fd.pdf)

### Inferences
- Model details that follow from the sources: small marker plates at intervals along the beam; cable trays or trench along one side carrying feeders to each block; section-switch cabinets at block boundaries (every 0.5–2 km); a launch-pad-end hall with converters and storage.
- Stator heating of ~40 GJ spread over ~5 km is ~8 MJ per metre per launch; this suggests water-cooling pipes along the stator, but no source confirmed such a design.

### Gaps
- No source found on maintenance walkway widths, protective fence heights, or covers/hoods specific to high-speed maglev or sled tracks. SCMaglev hood or cover structures over open sections were searched for, and no dimensions were found.
- Cooling designs for stator windings on a launch-duty track were not found in primary sources.
