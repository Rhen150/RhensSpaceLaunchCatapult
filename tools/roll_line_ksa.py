"""Rolls a craft north along a line of pavement in the running game: spawn at lat,lon (nose north), find the
height that puts it just over the pavement, spawn again moving, engines off, telemetry five times a second."""
import json, math, os, sys, time
sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "KsaBridge", "mcp")))
import server
lat, lon, speed, out = float(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
def res(a):
    return a.get("result", a)
at = f"{lat:.6f},{lon:.6f}"
a = res(server.send("spawn", dict(craft="CabinFlyer_1m_Kestrel", at=at, height=10.0, id="look", replace=True, gear="down"), timeout=120))
print("probe: height over deck", a.get("height_m"), "deck", a.get("deck_m"), "terrain", a.get("terrain_m"), "heading", a.get("heading_deg"), "over", a.get("over"))
h = 10.0 - (a["height_m"] - 2.0)
a = res(server.send("spawn", dict(craft="CabinFlyer_1m_Kestrel", at=at, height=h, id="look", replace=True, gear="down", speed=speed), timeout=120))
print("start: height arg", round(h, 2), "height over deck", a.get("height_m"), "speed", a.get("ground_speed_ms"))
rows, t0 = [], time.time()
while time.time() - t0 < 45:
    a = res(server.send("telemetry", {}, timeout=10))
    rows.append((round(time.time() - t0, 2), a.get("ground_speed_ms"), a.get("altitude_m"), a.get("height_m"), a.get("pitch_deg"), a.get("bank_deg"),
                 a.get("heading_deg"), a.get("lat"), a.get("lon"), (a.get("extra") or {}).get("gear", {}).get("touching"), a.get("climb_ms"), a.get("parts"), a.get("over")))
    if len(rows) > 20 and (rows[-1][1] or 0) < 1.0:
        break
    time.sleep(0.15)
json.dump(rows, open(out, "w"))
roll = [x for x in rows if x[9] and (x[1] or 0) > 2.0]
if not roll:
    print("never rolled:", rows[:4]); sys.exit()
north = (roll[-1][7] - roll[0][7]) * 111320.0
east = (roll[-1][8] - roll[0][8]) * 111320.0 * math.cos(math.radians(lat))
print(f"{len(rows)} samples, {len(roll)} rolling with wheels down; went {north:.0f} m north, {east:.0f} m east, from {roll[0][1]:.0f} to {roll[-1][1]:.0f} m/s in {roll[-1][0] - roll[0][0]:.0f} s")
for name, k in (("height over the pavement m", 3), ("pitch deg", 4), ("bank deg", 5), ("climb m/s", 10), ("wheels touching", 9)):
    v = [x[k] for x in roll[5:]]
    print(f"   {name}: {min(v):.2f} to {max(v):.2f}")
air = [x for x in rows[5:] if not x[9]]
print(f"   samples with no wheel down after the first second: {len(air)}; parts {rows[0][11]} -> {rows[-1][11]}; over: {sorted(set(str(x[12]) for x in rows))}")
