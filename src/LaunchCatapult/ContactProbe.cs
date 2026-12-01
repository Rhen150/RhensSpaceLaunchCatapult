using System.Collections.Concurrent;
using System.Numerics;
using BepuPhysics;
using BepuPhysics.Collidables;
using BepuPhysics.CollisionDetection;
using Brutal.Numerics;
using HarmonyLib;
using KSA;

namespace LaunchCatapult;

/// <summary>
/// Diagnostic for the track colliders (2026-11-19). With the trough boxes installed, the craft breaks
/// up on its first free physics step after release, although the export puts every wall top 1.1 m
/// under the craft's lowest side (checked offline for all 7,496 boxes: positions, sizes and angles
/// through the game's own Euler conversion). This logs what the game itself sees for the released
/// craft only, read only:
/// - where the game put the static collider it uses for the craft (ConstraintSim.UpdateStaticObjectCollider
///   places the nearest launch pad's boxes), against where that landmark's object is drawn;
/// - every part contact with real overlap the game reports (PartContactLoad.Report, the input to part
///   damage): depth, direction, and the contact point in the track's frame.
/// Worker threads only queue records; the main thread writes the log.
/// </summary>
internal static class ContactProbe
{
    private record struct Hit(float Depth, double3 PointCcf, Vector3 NormalPhys, Vector3 PointBody, string Other);
    private record struct Pad(double3 PositionCcf, doubleQuat Orientation);

    private static ConstraintSim? _sim;
    private static int _body = -1;
    private static ConstraintSim? _shownSim;     // the flown craft, while the collision view is on
    private static int _shown = -1;
    private static int _hits;
    private static readonly ConcurrentQueue<Hit> Hits = new();
    private static readonly ConcurrentQueue<Pad> Pads = new();
    private static double3 _lastPad;
    private record struct BodyPose(double3 BepuCcf, doubleQuat BepuQ, double3 StateCcf, doubleQuat StateQ, double3 BoxMin, double3 BoxMax, bool Awake);
    private static readonly ConcurrentQueue<BodyPose> Bodies = new();
    private static int _poses;

    [HarmonyPatch(typeof(PartContactLoad), nameof(PartContactLoad.BeginPass))]
    private static class Begin
    {
        [HarmonyPostfix]
        private static void Postfix(ConstraintSim sim)
        {
            try
            {
                // the flown craft, for the collision view's contact marks
                Vehicle? cv = ColliderView.On ? Program.ControlledVehicle : null;
                if (cv is null) _shown = -1;
                else
                    foreach (KeyValuePair<BodyHandle, VehicleUpdateState> kv in sim.HandleToState)
                        if (kv.Value.ReadOnlyVehicle == cv)
                        {
                            _shownSim = sim;
                            _shown = kv.Key.Value;
                            break;
                        }
                Vehicle? w = Sled.Watched;
                if (w is null)
                {
                    _body = -1;
                    _sim = null;
                    _poses = 0;
                    Interlocked.Exchange(ref _hits, 0);
                    return;
                }
                foreach (KeyValuePair<BodyHandle, VehicleUpdateState> kv in sim.HandleToState)
                {
                    if (kv.Value.ReadOnlyVehicle != w) continue;
                    _sim = sim;
                    _body = kv.Key.Value;
                    if (_poses < 6)
                    {
                        _poses++;
                        BodyReference b = sim.Simulation.Bodies[kv.Key];
                        RigidPose bp = b.Pose;
                        Quaternion bq = bp.Orientation;
                        BepuUtilities.BoundingBox box = b.BoundingBox;
                        VehicleUpdateState st = kv.Value;
                        Bodies.Enqueue(new BodyPose(st.Origin.PositionBub + Double3Ex.FromBepu(bp.Position), new doubleQuat(bq.X, bq.Y, bq.Z, bq.W),
                            st.Origin.PositionBub + st.Kinematic.PositionPhys, st.Kinematic.Body2Phys,
                            st.Origin.PositionBub + Double3Ex.FromBepu(box.Min), st.Origin.PositionBub + Double3Ex.FromBepu(box.Max), b.Awake));
                    }
                    if (kv.Value.BepuHandles.StaticObjectCollider is { } h)
                    {
                        RigidPose pose = sim.Simulation.Statics[h].Pose;
                        double3 at = kv.Value.Origin.PositionBub + Double3Ex.FromBepu(pose.Position);
                        if ((at - _lastPad).Length() > 1.0)
                        {
                            _lastPad = at;
                            Quaternion q = pose.Orientation;
                            Pads.Enqueue(new Pad(at, new doubleQuat(q.X, q.Y, q.Z, q.W)));
                        }
                    }
                    return;
                }
            }
            catch (Exception e)
            {
                Log.Error($"contact probe: {e.Message}");
            }
        }
    }

    [HarmonyPatch(typeof(PartContactLoad), nameof(PartContactLoad.Report))]
    private static class Report
    {
        [HarmonyPostfix]
        private static void Postfix(CollidablePair pair, BodyHandle body, float summedDepth, Vector3 normalPhys, Vector3 pointBody)
        {
            try
            {
                if (summedDepth > 0f && body.Value == _shown && _shownSim is { } vs && vs.HandleToState.TryGetValue(body, out VehicleUpdateState? vst))
                {
                    RigidPose vp = vs.Simulation.Bodies[body].Pose;
                    ColliderView.AddHit(vst.Origin.PositionBub + Double3Ex.FromBepu(vp.Position + Vector3.Transform(pointBody, vp.Orientation)), summedDepth);
                }
                if (body.Value != _body || _sim is not { } sim || summedDepth <= 0f) return;
                if (Interlocked.Increment(ref _hits) > 30) return;
                if (!sim.HandleToState.TryGetValue(body, out VehicleUpdateState? st)) return;
                RigidPose pose = sim.Simulation.Bodies[body].Pose;
                Vector3 world = pose.Position + Vector3.Transform(pointBody, pose.Orientation);
                CollidableReference other = pair.A.Mobility != CollidableMobility.Static && pair.A.BodyHandle.Value == body.Value ? pair.B : pair.A;
                string what = other.Mobility != CollidableMobility.Static ? "a body"
                    : st.BepuHandles.StaticObjectCollider is { } h && h.Value == other.StaticHandle.Value ? "the track boxes"
                    : st.BepuHandles.Terrain is { } t && t.Value == other.StaticHandle.Value ? "the terrain" : "another static";
                Hits.Enqueue(new Hit(summedDepth, st.Origin.PositionBub + Double3Ex.FromBepu(world), normalPhys, pointBody, what));
            }
            catch (Exception e)
            {
                Log.Error($"contact probe: {e.Message}");
            }
        }
    }

    /// <summary>Main thread: writes what the workers queued.</summary>
    public static void Drain(Celestial c)
    {
        while (Pads.TryDequeue(out Pad p))
        {
            LandmarkReference? best = null;
            double bestD = double.MaxValue;
            foreach (LandmarkReference lm in StaticSites.Placed)
            {
                double d = (lm.ForwardCcf - double3.Normalize(p.PositionCcf)).Length();
                if (d < bestD)
                {
                    bestD = d;
                    best = lm;
                }
            }
            if (best?.GetStaticObject() is not { } so) continue;
            best.GetAxesCcf(out double3 up, out double3 east, out double3 north);
            double3 drawn = best.ForwardCcf * (c.MeanRadius + c.GetTerrainHeightFromDirCcf(best.ForwardCcf)) + up * so.GroundOffset;
            double3 d3 = p.PositionCcf - drawn;
            double3 px = new double3(1, 0, 0).Transform(p.Orientation);
            Log.Info($"probe: track boxes of {best.Key} placed {double3.Dot(d3, up):F2} m up, {double3.Dot(d3, east):F2} m east, " +
                     $"{double3.Dot(d3, north):F2} m north of the drawn object; its x axis is {Math.Acos(Math.Clamp(double3.Dot(px, up), -1, 1)) * 180 / Math.PI:F2} deg off up");
        }
        while (Bodies.TryDequeue(out BodyPose b))
        {
            double3 Axes(doubleQuat q, double3 v) => Sled.TrackDir(v.Transform(q));
            double3 bp = Sled.TrackCoords(b.BepuCcf), sp = Sled.TrackCoords(b.StateCcf);
            double3 bx = Axes(b.BepuQ, new double3(1, 0, 0)), bz = Axes(b.BepuQ, new double3(0, 0, 1));
            double3 sx = Axes(b.StateQ, new double3(1, 0, 0)), sz = Axes(b.StateQ, new double3(0, 0, 1));
            // the bounding box is axis-aligned in the bubble's axes: its eight corners, highest and lowest over the track
            double lo = double.MaxValue, hi = double.MinValue;
            for (int k = 0; k < 8; k++)
            {
                var corner = new double3((k & 1) == 0 ? b.BoxMin.X : b.BoxMax.X, (k & 2) == 0 ? b.BoxMin.Y : b.BoxMax.Y, (k & 4) == 0 ? b.BoxMin.Z : b.BoxMax.Z);
                double z = Sled.TrackCoords(corner).Z;
                lo = Math.Min(lo, z);
                hi = Math.Max(hi, z);
            }
            Log.Info($"probe: physics body at {bp.X:F2} m past the release, {bp.Y:F2} m left, {bp.Z:F2} m up, x axis (along, left, up) ({bx.X:F3}, {bx.Y:F3}, {bx.Z:F3}), " +
                     $"z axis ({bz.X:F3}, {bz.Y:F3}, {bz.Z:F3}), awake {b.Awake}, its box corners {lo:F2} to {hi:F2} m up; " +
                     $"vehicle state at {sp.X:F2}, {sp.Y:F2}, {sp.Z:F2} m, x axis ({sx.X:F3}, {sx.Y:F3}, {sx.Z:F3}), z axis ({sz.X:F3}, {sz.Y:F3}, {sz.Z:F3})");
        }
        while (Hits.TryDequeue(out Hit h))
        {
            double3 tc = Sled.TrackCoords(h.PointCcf);
            Log.Info($"probe: overlap {h.Depth:F3} m with {h.Other} at {tc.X:F1} m past the release, {tc.Y:F2} m left, {tc.Z:F2} m above the guideway underside; " +
                     $"normal ({h.NormalPhys.X:F2}, {h.NormalPhys.Y:F2}, {h.NormalPhys.Z:F2}), point on the craft ({h.PointBody.X:F2}, {h.PointBody.Y:F2}, {h.PointBody.Z:F2})");
        }
    }
}
