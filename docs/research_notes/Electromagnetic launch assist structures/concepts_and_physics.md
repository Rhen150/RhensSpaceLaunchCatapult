# Electromagnetic Launch Assist for Orbital Rockets: Concepts, Precedents, and the Physics That Sets Their Size

Status legend used throughout: **[BUILT/TESTED]** = hardware existed and ran; **[PROPOSAL]** = paper study / design figure; **[DERIVED]** = arithmetic done in these notes from the cited inputs (not a source claim).

Unit conversions used: 1 ft = 0.3048 m; 1 mile = 1609.3 m; 1 mph = 0.44704 m/s; 1 lb = 0.4536 kg; 1 Mlb = 453.6 t; g = 9.81 m/s².

Primary-source note: the two key NASA scans (Blankson & Mankins 1996 slide paper, Gering 2002 KSC fellowship report) are image-only PDFs on NTRS. They were OCR'd locally for these notes; the MagLifter slide figures below were read directly off the rendered slide images, so they are reliable.

---

## 1. Studied concepts and their numbers

### Takeaway
There are two very different families. "Launch assist" (NASA MagLifter / Magnetic Launch Assist, 1994-2002; China's CASIC/Galactic Energy 2023-2028) gives a full-size rocket roughly 180-300 m/s (subsonic, about Mach 0.5-0.9) on a 1.5-5 km track at 1.5-3 g, then the rocket flies conventionally. "Direct launch" (StarTram Gen-1, SpinLaunch) tries to supply most of orbital speed (2-9 km/s) at 30-10,000 g, which forces vacuum tubes, cargo-only payloads and extreme exit heating. For a mountainside catapult carrying a normal rocket, MagLifter is the right template.

### Cited Findings

**NASA MagLifter (J. Mankins, NASA HQ / MSFC, 1994-1996) [PROPOSAL]**
- MagLifter is described as a "re-usable first stage" using magnetic levitation and propulsion, with a rocket or air-breathing combined-cycle second stage; a subscale demonstration was proposed. — [Blankson & Mankins 1996, NTRS 19960023619](https://ntrs.nasa.gov/citations/19960023619) (abstract) ; [PDF](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)
- "Configuration A, Mark III Full-Scale System" slide (dated 9/25/95), read off the slide: staging facility and vehicle fueling/final check-out on the flat at the mountain base; accelerator guideway runs ~2.5 miles (~4.0 km, horizontal distance on the drawing) from the start of the curve to the release point; total ascent "approximately 6,500 feet" (~1,980 m), from ~3,500 ft (~1,070 m) at the base to ~10,000 ft (~3,050 m) at release; launch/release angle 45° (55° design option); after release the empty carrier runs onto a near-level "decelerator guideway" 0.5-1.0 mile (0.8-1.6 km) long over the summit; "power storage sub-stations" distributed along the guideway; primary power system "e.g. SMES option" (superconducting magnetic energy storage) at the base; "engine start for pre-release check-out (design option)" on the upper track; a "gas membrane (design option)" near the top; guideway optionally in a tunnel (design option). — [Blankson & Mankins 1996, slide p.255](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)
- Same slide, reference vehicles: rocket ≤ 2.0 Mlb (≤ ~907 t) released at 600 mph (268 m/s); air-breathing/rocket (A/B-R) vehicle ≤ 0.5 Mlb (~227 t) at 1,200 mph (536 m/s). Configuration B (aerodynamic HRV) slide has the same geometry. — [Blankson & Mankins 1996, slides pp.255-256](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)
- Vehicle mounting on the slide: the HRV lies on a long flat "MagLev Accelerator-Carrier Vehicle" with several "structural supports (distribution of loads on payload vehicle)"; cross-section shows the carrier straddling a maglev guideway set in a trough, with the rocket riding horizontally (along the track axis) above it. — [Blankson & Mankins 1996, slide p.255](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)
- Payload sensitivity chart (launch from 10,000 ft, to 28.5° / 120 nmi orbit): benchmark reusable SSTO of 1.2 Mlb GLOW (~544 t) launched conventionally (0 mph, 90°, sea level) delivers ~16,000 lb (~7.3 t); "Case 1" 300 mph (134 m/s) from 10,000 ft delivers ~29,000 lb at 45° attitude (peak ~31,000 lb at 60-75°); "Case 2" 600 mph (268 m/s) from 10,000 ft delivers ~39,000 lb (~17.7 t, the "analysis reference case") at 45°, peaking ~42,000 lb near 60-65°. Payload falls steeply below ~30° (to ~10-13 klb at 0°, horizontal). Payload at 600 mph is therefore ~2.4x the conventional benchmark. — [Blankson & Mankins 1996, slide p.258](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)
- A MagLifter site-selection contractor report (NASA CR-203492, Nov 1995, Colorado Office of Space Advocacy, Burke/Slaughter/Beer) states the catapult must be "located on and around a mountain with sufficient relief" and sets preliminary site-selection criteria. No site names were visible in the abstract. — [NTRS 19970010433](https://ntrs.nasa.gov/citations/19970010433)
- Secondary summary: MagLifter example = launch of an ELV at 270 m/s (600 mph); mountain peak 3,000 m; claimed +80% payload to LEO vs a conventional pad; SSTO liftoff mass -35% (engines 6 → 4 in one case); ~30 GJ (8,300 kWh) electrical energy per 500-t rocket launch at ~90% efficiency; 1994 maglev guideway cost $10-20 M per mile; maintenance ~1%/yr of capital; sled turnaround "on the order of hours". Cites a 2005 NASA "Maglifter Tradeoff Study" (NAS8-98033). — [Wikipedia: Rocket sled launch](https://en.wikipedia.org/wiki/Rocket_sled_launch)
- That same article gives the track angle as "55° from vertical" for an SSTO; the primary slide says 45° (55° option) **from horizontal**. Treat the Wikipedia wording as a likely error. — [Wikipedia: Rocket sled launch](https://en.wikipedia.org/wiki/Rocket_sled_launch) vs [Blankson & Mankins 1996](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)

**NASA MSFC / KSC "Magnetic Launch Assist" technology program (1998-2002) [mix]**
- Goal stated by MSFC (Jacobs, 10th EML Symposium, April 2000): 600 ft/s (183 m/s) in under 10 seconds [PROPOSAL]; key challenges named: energy storage, power switching, **separation of a very large vehicle from its carrier**, and aerodynamics of the vehicle on the carrier; aim to mature the technology within 10 years for "launching a full sized space vehicle off a MagLev rail". — [Jacobs 2000, NTRS 20000068443](https://ntrs.nasa.gov/citations/20000068443)
- NASA 1999 photo caption: full-scale operational track "about 1.5 miles long" (2.4 km), accelerating a vehicle to 600 mph (268 m/s) in 9.5 s [PROPOSAL]; experimental MSFC track 100 ft long (30.5 m), ~2 ft wide (0.6 m), ~1.5 ft high (0.46 m), on concrete pedestals, linear induction motor [BUILT]. — [NASA image caption, Oct 1999, Google Arts & Culture](https://artsandculture.google.com/asset/research-technology/nQGmINiCG5iF1w)
- MSFC with PRT Advanced Maglev Systems (Park Forest, IL) installed a 50-ft (15 m) maglev track in Sept 1999, planned extension to 400 ft (122 m); a model spacecraft went 0-60 mph (27 m/s) in under 0.5 s, levitated ~0.5 in (~13 mm) [BUILT/TESTED]. — [ScienceDaily, Oct 1999](https://www.sciencedaily.com/releases/1999/10/991007152354.htm) (via search summary; the 100-ft figure in the photo caption conflicts with the 50-ft figure, possibly different tracks/dates)
- Three MSFC-funded demonstration tracks (Gering 2002, Table 2; OCR of a scrambled table, row mapping partly uncertain): Foster-Miller Inc. (EDL with permanent magnets and null-flux coils; delivered to KSC, relocated to Florida Tech, being fitted with sensors); Lawrence Livermore (EDL with Halbach permanent-magnet arrays, "Inductrack"); PRT Advanced Maglev (EML with powered coils, at MSFC, flywheel delivers power separate from propulsion). Notes in the table include "excessive magnetic drag" and an incorrect null-flux coil dimension communicated to a manufacturer. [BUILT] — [Gering 2002, NTRS 20030062827](https://ntrs.nasa.gov/api/citations/20030062827/downloads/20030062827.pdf)
- CEM (Univ. of Texas Center for Electromechanics) and Foster-Miller studies both concluded that accelerating a 1 Mlb (455 t) vehicle to Mach 0.85 (300 m/s) needs a track of about 3 km, 24 GJ of flywheel storage and ~5 GW pulsed power; ~9 utility-sized steel flywheels, mostly at the high-speed end of the track [PROPOSAL]. — [Gering 2002](https://ntrs.nasa.gov/api/citations/20030062827/downloads/20030062827.pdf)
- Gering frames the payoff: the Shuttle burned on the order of 1 Mlb of solid propellant to reach nearly Mach 1 (~1,000 km/h); the same speed from a maglev track would cost "about $1,000" of electricity. — [Gering 2002](https://ntrs.nasa.gov/api/citations/20030062827/downloads/20030062827.pdf)
- 2011 UAH IAC paper analysed MSFC launch assist vs conventional rockets; abstract repeats "up to 600 mph", with the vertical component depending on track orientation and handoff to rocket propulsion near the end of the track. Full text paywalled. — [Poleacovschi & Anderson, IAC-11.D2.5.6](https://iafastro.directory/iac/archive/browse/IAC-11/D2/5/10466/)

**StarTram (Powell, Maise, Paniagua, Rather; 2001-2010) [PROPOSAL]**
- Gen-1 (cargo): evacuated tunnel 130 km long, exiting at a mountain peak (6,000 m reference; 3-7 km range), exit angle 10°, exit velocity 8.78 km/s, 30 g in the tube, atmospheric drag loss 0.8 km/s, circularization burn 0.63 km/s, momentary 20 g deceleration at exit halving within 4 s, stagnation heating ~30 kW/cm² falling below 10 kW/cm² within seconds, transpiration water cooling up to ~100 L/m²/s; 40-t craft 2 m diameter × 13 m long, Cd 0.09; plasma window ~2.5 MW for a 3 m aperture; SMES ~50 GW average / 100 GW peak for 30 s; ~2 GW peak per tonne of vehicle; 10 cm levitation gap; $19 B construction; $43/kg claimed. — [Wikipedia: StarTram](https://en.wikipedia.org/wiki/StarTram), citing Powell et al. 2001 IEEE Aerospace Conf. and "StarTram2010"
- Gen-2 (passengers): 1,000-1,500 km tube, 2-3 g, exit at 22 km altitude in a magnetically levitated tube; Antarctic ice sheet (~3 km elevation) named as a site; $67 B. — [Wikipedia: StarTram](https://en.wikipedia.org/wiki/StarTram)
- Secondary sources disagree on Gen-1 tube length (110 km vs 130 km). — [Space.com 2017](https://www.space.com/38384-could-startram-revolutionize-space-travel.html) and others in search results; 130 km matches the 30 g / 8.78 km/s kinematics (see §3).
- StarTram is described as descending from MagLifter ("a few hundred m/s with a short track"). — [Wikipedia: StarTram](https://en.wikipedia.org/wiki/StarTram)

**SpinLaunch (contrast; rotary, not linear) [mix]**
- 33 m diameter Suborbital Accelerator at Spaceport America [BUILT]; first test flight Oct 2021 reached supersonic speed and was recovered [TESTED]. Planned orbital accelerator 100 m diameter vacuum chamber, ~8,100 km/h (~2.25 km/s) release, payloads must survive >10,000 g; a rocket stage completes orbit [PROPOSAL]; 100-year land lease on Adak Island, Alaska (Oct 2024). — [New Space Economy profile 2024](https://newspaceeconomy.ca/2024/02/12/spinlaunch-company-profile/); [Aerospace Testing International](https://aerospacetestinginternational.com/?p=15068) (search-result summaries; secondary)

**Rocket-sled and maglev-sled analogs [BUILT/TESTED]**
- Holloman High Speed Test Track: almost 10 miles long; two rails 50,788 ft (15.48 km); narrow gauge 15,200 ft (4.63 km); gauges 7 ft (2.13 m) and 26.31 in (0.668 m); alignment within 0.005 in (0.13 mm); continuously welded; sled velocities approaching 10,000 ft/s (3.05 km/s). — [Blankson & Mankins 1996, slide p.246](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)
- Holloman record: 6,453 mph (2,885 m/s, Mach 8.5). — [Wikipedia: Rocket sled launch](https://en.wikipedia.org/wiki/Rocket_sled_launch), citing USAF 2011
- 1996 Holloman maglev upgrade options: extend track 7 km (no maglev) 2.5 → 2.7 km/s; extend 7 km with maglev 2.5 → 3.5 km/s with much reduced vibration; extend 9 km with maglev → 3.7 km/s. Rationale: slipper/rail impacts cause vibration exceeding flight environments. Projected maglev sled ground speeds Mach 8-11 at sea level [PROPOSAL]. — [Blankson & Mankins 1996, slides pp.248-249](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)
- Holloman built a 100-ft maglev section in the mid/late 1990s with NbTi superconducting magnets and null-flux sidewall coils; it suffered repeated quenches (General Atomics, Boeing, Bechtel, Foster-Miller) [TESTED, failed]. — [Gering 2002](https://ntrs.nasa.gov/api/citations/20030062827/downloads/20030062827.pdf)
- Holloman later set a maglev sled record of 633 mph (283 m/s) in 2016. — [USAF: "Test track takes levitation to new speeds"](https://www.af.mil/News/Article-Display/Article/124214/test-track-takes-levitation-to-new-speeds/) (title/search snippet; article not fetched)
- US Navy EMALS design target (as of 2002): 100,000 lb (45 t) aircraft to 67 m/s (130 kt) over 330 ft (~100 m) of carrier deck. — [Gering 2002](https://ntrs.nasa.gov/api/citations/20030062827/downloads/20030062827.pdf)

**Recent (2015-2026) proposals**
- China: CASIC completed a high-temperature-superconducting maglev test for electromagnetic space launch in Sept 2023, 234 km/h (65 m/s) on a 380 m track [TESTED]; Galactic Energy plans an electromagnetic launch pad by 2028 that accelerates rockets above Mach 1 **before ignition** [PROPOSAL]; CASIC and Ziyang government testing an electromagnetic launch verification platform. — [SCMP, March 2025](https://www.scmp.com/news/china/science/article/3303761/china-bid-challenge-giant-spacex-deploying-maglev-rocket-launch-pad-2028) (via search summary)
- Radian (Seattle) spaceplane concept: takeoff from a ~2-mile (3.2 km) rail sled [PROPOSAL; uses a rocket sled, not necessarily electromagnetic]. — [TechSpot thread reposting news](https://www.techspot.com/community/topics/rocket-powered-sleds-poised-to-launch-space-planes-into-reality.287961) (weak source)
- Auriga Space (EM launch replacing the first stage; $5 M seed) and Moonshot Space (Israel, EM kinetic launch) exist as startups; no numbers found. — [search results incl. theinnovator.news](https://theinnovator.news/startup-of-the-week-moonshot-space/)

### Inferences
- For a believable mountainside catapult in a game, the MagLifter Mark III slide is close to a ready blueprint: base at ~1 km altitude, release at ~3 km, ~2 km of climb over ~4 km horizontal, 45° release, 268 m/s, then a 0.8-1.6 km run-out for the carrier over the summit.
- Every NASA number clusters at 180-300 m/s, i.e. just subsonic. That is a deliberate choice to avoid transonic drag rise and shock loads near the ground (Gering's 300 m/s is explicitly "Mach 0.85").

### Gaps
- No primary source found giving carrier (sled) mass as a fraction of vehicle mass for MagLifter. The 2005 "Maglifter Tradeoff Study" (NAS8-98033) and the CEM report (Caprio & Zowarka, RF-201, 2001) and Dill & Meeker (Foster-Miller, 2000) likely contain it, but were not located online.
- The 400-ft MSFC track's tested speeds were not found (the "57 mph" figure in the task brief could not be confirmed).
- The 2011 UAH paper's track length/angle figures are paywalled.

---

## 2. Typical design numbers (speed, g, length, slope, altitude, exit angle, gains)

### Takeaway
Launch assist: 180-300 m/s (up to 536 m/s for an air-breather), ~1.5-3 g along-track (crew-compatible), 1.3-5 km of track, 30-45° release (55° option), release at ~3 km altitude, payload roughly ×1.8-2.4. Direct launch: km/s speeds at 30 g (cargo) or 2-3 g (crew, needs 1,000+ km of track).

### Cited Findings
| Concept | Exit speed | Accel | Track | Exit angle / altitude | Status | Source |
|---|---|---|---|---|---|---|
| MagLifter Mk III (rocket) | 600 mph = 268 m/s | not stated on slide | ~2.5 mi (4 km) horiz. accelerator + 0.5-1 mi decelerator | 45° (55° opt.), ~10,000 ft (3,050 m), base 3,500 ft | Proposal | [Blankson & Mankins 1996](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf) |
| MagLifter Mk III (A/B-R) | 1,200 mph = 536 m/s | – | same | same | Proposal | same |
| MSFC full-scale (1999) | 600 mph = 268 m/s in 9.5 s | ~2.9 g [DERIVED] | ~1.5 mi (2.4 km) | – | Proposal | [NASA caption](https://artsandculture.google.com/asset/research-technology/nQGmINiCG5iF1w) |
| MSFC goal (2000) | 600 ft/s = 183 m/s in <10 s | ≥1.9 g [DERIVED] | ≥0.9 km [DERIVED] | – | Proposal | [Jacobs 2000](https://ntrs.nasa.gov/citations/20000068443) |
| CEM / Foster-Miller (455 t) | 300 m/s (M 0.85) | ~1.5 g [DERIVED] | ~3 km | – | Proposal | [Gering 2002](https://ntrs.nasa.gov/api/citations/20030062827/downloads/20030062827.pdf) |
| Galactic Energy / CASIC | > Mach 1 | – | – | – | Proposal (2028) | [SCMP 2025](https://www.scmp.com/news/china/science/article/3303761/china-bid-challenge-giant-spacex-deploying-maglev-rocket-launch-pad-2028) |
| StarTram Gen-1 | 8.78 km/s | 30 g | 130 km | 10°, 6,000 m | Proposal | [Wikipedia StarTram](https://en.wikipedia.org/wiki/StarTram) |
| StarTram Gen-2 | (orbital) | 2-3 g | 1,000-1,500 km | exits at 22 km | Proposal | same |
| SpinLaunch orbital | ~2.25 km/s | >10,000 g | 100 m dia. rotor | – | Proposal | [New Space Economy](https://newspaceeconomy.ca/2024/02/12/spinlaunch-company-profile/) |

- Payload gains: MagLifter chart ~16 klb → ~29 klb (300 mph) → ~39 klb (600 mph) for a 1.2 Mlb-class reusable vehicle, all launched from 10,000 ft at 45°. — [Blankson & Mankins 1996, slide p.258](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)
- Claimed +80% payload to LEO; -35% SSTO liftoff mass; a Mach 2+ sled assist could cut propellant to orbit by 40% or more; engine efficiency at altitude +5%. — [Wikipedia: Rocket sled launch](https://en.wikipedia.org/wiki/Rocket_sled_launch)
- g-limits: StarTram Gen-1 30 g is "cargo only"; Gen-2 holds 2-3 g for passengers. — [Wikipedia: StarTram](https://en.wikipedia.org/wiki/StarTram)

### Inferences
- [DERIVED] Direct delta-v contribution of MagLifter: 268 m/s of speed plus 1,980 m of climb. The climb is worth √(2gh) ≈ 197 m/s equivalent in energy terms. Together that is only ~3-4% of the ~9.3-9.5 km/s needed to reach LEO. The large payload gain (×2.4 on the chart) comes from the compounding of the rocket equation on a marginal SSTO, plus reduced gravity loss in the first, slowest seconds of flight (when a rocket burns propellant fastest per m/s gained) and thinner air at 3 km.
- [DERIVED] Energy check, MagLifter 907 t at 268 m/s: kinetic 32.6 GJ, plus potential (1,980 m) 17.6 GJ = ~50 GJ before losses. For the Wikipedia 500 t case: 18.2 GJ kinetic + ~9.8 GJ potential ≈ 28 GJ, /0.9 ≈ 31 GJ, consistent with the cited "~30 GJ".
- [DERIVED] Peak power = m·a·v. CEM case: 455,000 kg × 15 m/s² × 300 m/s ≈ 2.0 GW before drag and losses; the studies' 5 GW figure includes those.
- [DERIVED] Kinematics: track length L = v²/(2a). 268 m/s at 1 g → 3.66 km; at 2 g → 1.83 km; at 3 g → 1.22 km. 300 m/s at 1.5 g → 3.06 km (matches CEM's "about 3 km"). StarTram 8,780 m/s at 30 g → 131 km (matches 130 km). On an incline at angle θ, the motor must also supply g·sinθ (0.71 g extra at 45°).
- [DERIVED] Atmospheric density at release altitude (US Std. Atm.): sea level 1.225 kg/m³; 3,050 m 0.905 (-26%); 6,000 m 0.660 (-46%).

### Gaps
- No primary source gives a MagLifter acceleration in g; values above are derived.
- The Wikipedia claim "air at 2,500 m is 39% thinner" disagrees with the standard atmosphere (density at 2,500 m ≈ 0.957 kg/m³, ~22% thinner). Treat that claim as an error.

---

## 3. Track shape and pull-up curvature

### Takeaway
The pull-up from horizontal to the release angle must happen **while the vehicle is slow**, at the bottom of the run. The radius needed scales with v², so a curve at full speed would be kilometres long. MagLifter's drawing does exactly this: a flat run at the base, a concave-up bend at the foot of the mountain, then a long ramp that steepens to a 45° straight section at the top.

### Cited Findings
- MagLifter Mk III profile: flat staging and fueling area at the base, a circled curve where the flat track turns up the mountain at its foot, accelerator guideway climbing the slope (concave-up, steepening), release at 45° near the crest, decelerator guideway running nearly level along the summit ridge beyond the release point. Average slope base-to-release = 6,500 ft rise over ~2.5 mi horizontal. — [Blankson & Mankins 1996, slide p.255](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)
- StarTram Gen-1 uses an underground evacuated tunnel that runs up inside a mountain to a 10° exit at the peak. — [Wikipedia: StarTram](https://en.wikipedia.org/wiki/StarTram)

### Inferences
- [DERIVED] Average MagLifter slope: atan(1,981 m / 4,023 m) ≈ 26°. The release is 45°, so the profile must be curved (concave-up), not a constant slope. A constant 45° ramp from base to release would be only ~2.8 km long for the same 1,980 m climb.
- [DERIVED] Pull-up radius. Moving along a vertical arc of radius R at speed v, the extra normal load is Δn = v²/(g·R), so R = v²/(Δn·g). The vehicle feels Δn + cos θ in total. A rocket stack is a long, slender beam resting on a few supports, so the transverse load is what matters structurally.

| v (m/s) | R at Δn = 0.5 g | R at 1 g | R at 2 g | R at 3 g |
|---|---|---|---|---|
| 50 | 510 m | 255 m | 127 m | 85 m |
| 100 | 2.04 km | 1.02 km | 510 m | 340 m |
| 200 | 8.15 km | 4.08 km | 2.04 km | 1.36 km |
| 268 (MagLifter) | 14.6 km | 7.32 km | 3.66 km | 2.44 km |
| 300 | 18.3 km | 9.17 km | 4.59 km | 3.06 km |
| 600 (≈Mach 2) | 73.4 km | 36.7 km | 18.3 km | 12.2 km |
| 8,780 (StarTram, at 30 g) | – | – | – | 262 km at 30 g |

- [DERIVED] Arc length to turn through angle Δθ = R·Δθ (radians). A 45° turn (0.785 rad) at 268 m/s and 1 g extra would need 5.7 km of track, longer than the whole MagLifter accelerator. At 100 m/s and 1 g it needs only 0.8 km. That is why the bend goes at the base, and why the final steepening near the top must be gentle.
- [DERIVED] StarTram's 10° turn at 8.78 km/s even at 30 g transverse needs ~46 km of arc. That forces its very shallow 10° exit and the tube following the mountainside curvature over tens of km.
- Practical modelling profile (inferred): (1) level loading/fueling yard, (2) bend of a few hundred metres radius at <100 m/s, (3) long concave-up ramp whose curvature keeps v²/R near a constant 0.3-1 g, (4) a straight final section at the release angle (30-45°) a few hundred metres long so the vehicle is aligned and stable at separation, (5) a crest transition into a near-level or downward-curving decelerator for the empty carrier.

### Gaps
- No source states the actual pull-up radius or curvature law used in the MagLifter drawing; it is a sketch.

---

## 4. Carriage, mounting, separation, ignition and sled recovery

### Takeaway
In every NASA concept the rocket rides horizontally along the track axis on a long, flat maglev "carrier" with several support points that spread the load. The engines may light on the upper track for a pre-release check; the vehicle releases at the top of the incline; the empty carrier continues onto a dedicated decelerator guideway and is reused within hours.

### Cited Findings
- Carrier: "MagLev Accelerator-Carrier Vehicle", a flat pallet as long as the vehicle, with multiple "structural supports (distribution of loads on payload vehicle)". The cross-section shows the carrier wrapping a central maglev guideway in a trough, with lateral fins/outriggers. — [Blankson & Mankins 1996, slide p.255](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)
- Ignition: "Engine start for pre-release check-out (design option)" is marked on the upper accelerator section, before the release point. — [same slide](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)
- Counter-example: Galactic Energy's concept accelerates the rocket above Mach 1 **before ignition**. — [SCMP 2025](https://www.scmp.com/news/china/science/article/3303761/china-bid-challenge-giant-spacex-deploying-maglev-rocket-launch-pad-2028)
- Separation of "a very large vehicle from its carrier" is named as one of four principal technology challenges. — [Jacobs 2000](https://ntrs.nasa.gov/citations/20000068443)
- Braking and recovery: the carrier runs onto a 0.5-1.0 mile "decelerator guideway" beyond the release point. — [Blankson & Mankins 1996, slide p.255](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf). Sled turnaround is "on the order of hours". — [Wikipedia: Rocket sled launch](https://en.wikipedia.org/wiki/Rocket_sled_launch)
- MSFC 1999 test model: a model spacecraft on a carrier on a 100-ft LIM track; levitation ~0.5 in. — [NASA caption](https://artsandculture.google.com/asset/research-technology/nQGmINiCG5iF1w); [ScienceDaily 1999](https://www.sciencedaily.com/releases/1999/10/991007152354.htm)
- Levitation gaps: superconducting magnets allow larger, safer 7-10 cm gaps (Gering); StarTram assumes 10 cm. — [Gering 2002](https://ntrs.nasa.gov/api/citations/20030062827/downloads/20030062827.pdf); [Wikipedia: StarTram](https://en.wikipedia.org/wiki/StarTram)
- Power hardware along the track: distributed "power storage sub-stations"/"periodic power storage units" beside the guideway, and primary storage (SMES option) at the base. — [Blankson & Mankins 1996](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf). The CEM/Foster-Miller design used ~9 large steel flywheels, mostly at the high-speed end of the track. — [Gering 2002](https://ntrs.nasa.gov/api/citations/20030062827/downloads/20030062827.pdf)

### Inferences
- [DERIVED] Carrier braking: an empty carrier arriving at 268 m/s and stopping in 805 m needs ~4.5 g; in 1,609 m it needs ~2.3 g (level track, before aero drag helps). Running the decelerator uphill or using eddy-current/regenerative braking in the LIM would shorten it.
- Ignition before release (engine check on the rails) has an obvious safety logic: an engine-out can still be aborted onto the decelerator with the vehicle still attached. This is an inference, not stated in the slide.
- For the model: long flat carrier, 3-4 cradle saddles under the rocket's thrust structure and tank rings, rocket axis parallel to the rails, a central guideway beam or trough, power substations as repeating blockhouses along the ramp.

### Gaps
- No primary figure for carrier mass vs vehicle mass, the release mechanism (pyrotechnic, hook, or the carrier simply braking away), or abort procedure.

---

## 5. Aerodynamics near the ground, and why mountains

### Takeaway
At 270-300 m/s near the ground, dynamic pressure is already at or above a normal rocket's max-Q (~30-35 kPa), and the vehicle is transonic right next to a guideway that adds channel-flow drag. Mountains help by thinning the air ~26% at 3 km, by giving free altitude, and by naturally supplying the slope. They do not fix the problem, which is why every launch-assist study stops just below Mach 1.

### Cited Findings
- MagLifter release altitude ~10,000 ft (3,050 m); payload chart assumes launch from 10,000 ft. — [Blankson & Mankins 1996](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)
- Site report: the catapult must sit "on and around a mountain with sufficient relief". — [NTRS 19970010433](https://ntrs.nasa.gov/citations/19970010433)
- StarTram Gen-1 exit at a 3-7 km peak (6 km reference); Gen-2 site: Antarctic ice sheet (~3 km). — [Wikipedia: StarTram](https://en.wikipedia.org/wiki/StarTram)
- Atlas V 551 reaches max-Q at ~30,000 ft and throttles to 60% for ~30 s through it. — [Wikipedia: Rocket sled launch](https://en.wikipedia.org/wiki/Rocket_sled_launch)
- CEM/Foster-Miller drag models were first-order only: frontal-area drag, no induced drag from lifting bodies, no aeroelasticity, **no drag from the concrete guideway trough the carrier rides in**. — [Gering 2002](https://ntrs.nasa.gov/api/citations/20030062827/downloads/20030062827.pdf)
- Maglev high-speed sled design issues listed by NASA/Holloman: viscous effects, **channel flow**, shock impingement, aeroheating, drag reduction, controllability, time-dependent vehicle characteristics. — [Blankson & Mankins 1996, slide p.253](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)
- StarTram's exit at 8.78 km/s produces 20 g deceleration and ~30 kW/cm² stagnation heating, needing a plasma window at the tube mouth. — [Wikipedia: StarTram](https://en.wikipedia.org/wiki/StarTram)

### Inferences
- [DERIVED] Dynamic pressure q = ½ρv²: 268 m/s at sea level ≈ 44 kPa; at 3,050 m ≈ 32.5 kPa; 300 m/s at 3,050 m ≈ 40.7 kPa. A MagLifter rocket therefore leaves the rails already at max-Q and must be built for it from the first second.
- [DERIVED] Mach number: speed of sound at 3,050 m ≈ 328 m/s, so 268 m/s ≈ Mach 0.82. That is the reason for the Mach 0.85 ceiling: above ~0.85, transonic drag rise and shock buffet on a vehicle in ground effect over a trough get much worse.
- The vehicle shape on the carrier is aerodynamically bad: a nose-first body sitting in a trough. A long nose fairing on the carrier, or a tunnel/"gas membrane" over the guideway (both drawn as MagLifter design options), are the obvious ways the studies hedged this.
- Equatorial high mountains are the natural candidates for a launch site, but none were named in the sources found.

### Gaps
- No specific mountain site from the MagLifter site study was found online. Commonly discussed candidates (e.g. Andean or East African peaks) could not be sourced and are not listed.

---

## 6. Failure modes and engineering challenges identified

### Takeaway
The studies agree on four hard problems. First, energy storage and switching at the GW scale. Second, maglev stability at high speed under acceleration. Third, clean separation of a huge vehicle from its carrier. Fourth, aerodynamics and vibration of a vehicle on a carrier in a trough. Holloman's superconducting maglev sled actually failed in test from vibration-induced magnet quenches.

### Cited Findings
- Four MSFC challenges: energy storage, power switching, separation of a very large vehicle from its carrier, vehicle aerodynamics on the carrier. — [Jacobs 2000](https://ntrs.nasa.gov/citations/20000068443)
- Energy and power: a 455 t, 300 m/s system "would redefine the state of the art" in flywheel storage (24 GJ) and pulsed power distribution (~5 GW). — [Gering 2002](https://ntrs.nasa.gov/api/citations/20030062827/downloads/20030062827.pdf)
- Electrodynamic-levitation stability problems (Gering's list): near-zero intrinsic damping; negative damping from eddy currents above a characteristic speed (a flutter-like self-excited oscillation, compared with the Tacoma Narrows collapse); "spiky" triangle-wave restoring forces from discrete null-flux coils; these impulses become compressed in time during acceleration, pushing energy to higher frequencies and multiple resonances; passive damping plates lose effectiveness the further the sled moves off centre; coupled modes (lateral-roll "listing", pitch-heave "porpoising", lateral-yaw "snaking", yaw-roll-pitch "screw motion"); potential chaotic dynamics. — [Gering 2002](https://ntrs.nasa.gov/api/citations/20030062827/downloads/20030062827.pdf)
- Holloman maglev failure: NbTi superconducting magnets quenched repeatedly. General Atomics traced it to ~2 kHz vibrations from null-flux-coil impulses and rocket-engine impulses, which heated a magnetic damping plate over the magnets. Helium boil-off was up to 30%. The sled was redesigned but never rebuilt for lack of funds. — [Gering 2002](https://ntrs.nasa.gov/api/citations/20030062827/downloads/20030062827.pdf)
- Conventional rocket sleds: rail-induced loads and vibration that can exceed flight environments, slipper wear; maglev removes these. — [Blankson & Mankins 1996, slide p.247](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)
- Ground-maglev issues carried over: magnet design, cryogenics and helium management, high-speed switching, primary/secondary suspension, power supply interface with the utility grid, construction cost. — [Blankson & Mankins 1996, slide p.260](https://ntrs.nasa.gov/api/citations/19960023619/downloads/19960023619.pdf)
- StarTram-specific: 20 g exit deceleration, extreme exit heating, tube vacuum and plasma-window power, 50-100 GW SMES. — [Wikipedia: StarTram](https://en.wikipedia.org/wiki/StarTram)
- SpinLaunch-specific: >10,000 g limits payloads to hardened cargo. — [New Space Economy](https://newspaceeconomy.ca/2024/02/12/spinlaunch-company-profile/)

### Inferences
- A failed release at the top of a 45° ramp is the scariest single failure for a crewed or fully fuelled vehicle: a several-hundred-tonne stack at 270 m/s is still attached to a carrier that is about to brake hard. This explains the emphasis on "separation" and the option of lighting engines before release.
- Alignment matters: Holloman holds 0.13 mm rail alignment over 15 km. A mountainside guideway would have to be built and maintained to a comparable standard over thermal cycles, settling and seismic movement.

### Gaps
- No quantitative failure analysis (abort modes, release-failure loads) was found in public sources.
