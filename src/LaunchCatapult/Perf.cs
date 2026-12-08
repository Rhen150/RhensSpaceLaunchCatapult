using System;
using System.Runtime.CompilerServices;
using KSA;

namespace LaunchCatapult;

/// <summary>
/// The mod's own steps, named in the game's profiler, so that the game's recorder (KSA.ProfilerCapture, run by
/// KSA_Modding/scripts/perf_capture.sh, or the bridge's "profile" command) and the game's profiler window show
/// what this mod takes each frame apart from the game's work round it. Owner, 2026-12-07: "i need to make sure
/// nothing in my mods will cause problems for other people's potato computers". The same idea as ProcAeroParts'
/// Perf.cs.
///
/// Use: <c>using var perfZone = Perf.Zone(Perf.Lights);</c> at the top of the step. Costs two tests of a flag
/// while the profiler is not recording. Main thread only: the game's profiler is one thread's, and a zone opened
/// on a worker would spoil the frame, so anything else is left out.
/// </summary>
internal static class Perf
{
    public static readonly ProfilerTag Lights = new("LaunchCatapult.Lights"u8);
    public static readonly ProfilerTag Sled = new("LaunchCatapult.Sled"u8);

    private static int _mainThread;

    /// <summary>Called from the mod's per-frame entry, which the game calls on its main thread.</summary>
    public static void OnMainThread() { if (_mainThread == 0) _mainThread = Environment.CurrentManagedThreadId; }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Scope Zone(ProfilerTag tag) => new(tag);

    internal readonly struct Scope : IDisposable
    {
        private readonly bool _open;

        public Scope(ProfilerTag tag)
        {
            _open = Profiler.MainThread.IsActive && _mainThread != 0 && Environment.CurrentManagedThreadId == _mainThread;
            if (_open) Profiler.MainThread.Begin(tag);
        }

        public void Dispose() { if (_open) Profiler.MainThread.End(); }
    }
}
