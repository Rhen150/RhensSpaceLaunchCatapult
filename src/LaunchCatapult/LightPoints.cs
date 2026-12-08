using System.Runtime.InteropServices;
using System.Text;
using Brutal;
using Brutal.Numerics;
using Brutal.ShaderCApi;
using Brutal.VulkanApi;
using Brutal.VulkanApi.Abstractions;
using Core;
using HarmonyLib;
using KSA;
using KSA.Rendering;
using RenderCore;
using RenderCore.Shaders;

namespace LaunchCatapult;

/// <summary>
/// Draws the site's lights as glowing points, in the game's own picture.
///
/// Why the mod draws anything itself: KSA's static-object shader never reads the emissive texture
/// (docs/EXPORT.md, "No glow"), so a lamp's lens is a patch of paint that the night turns black. The
/// game's lights (Lights.cs gives the floodlights some) light surfaces but are not themselves seen. A
/// runway is found at night by its lights, from kilometres off, so each lens gets a small square facing
/// the camera with a bright middle, added to the picture.
///
/// Where it is drawn: at the end of the game's main pass, right after the last static objects
/// (a postfix on StaticObjectRenderer.WriteCommandsColor, for its last call of the pass, the blended
/// bucket; the one-line public WriteCommandsBlended that makes that call is small enough for the
/// runtime to inline, and an inlined method's patch never runs). The pass is still open there, so the
/// points go into the same picture and are tested against the same depths as everything else: a light
/// behind a hill, a building or the craft is hidden. They write no depth. The game's bloom, exposure
/// and anti-aliasing come after and treat them as part of the scene.
///
/// The pipeline is built by hand, after the game's InstancedStarTechnique and
/// RenderTechnique.CreatePipeline, because the game's base class takes shaders only from its asset
/// list. It is built for the main view's picture (Program.OffscreenTarget) and built again when that
/// picture's sample count changes (the anti-aliasing setting). Only the main view is drawn: the small
/// views have targets of their own. Any failure switches the drawing off for the session and logs why;
/// the rest of the mod carries on.
/// </summary>
internal static unsafe class LightPoints
{
    /// <summary>One light as the vertex shader reads it (LightPointShaders.Vert).</summary>
    [StructLayout(LayoutKind.Sequential)]
    public struct Instance
    {
        public float4 PosRadius;     // xyz: metres from the camera (the game's "ego" frame); w: glow radius, metres
        public float4 ColorMin;      // rgb: colour added at the middle; a: smallest radius, pixels
    }

    // 4096 until 2026-12-08: the Cape airfield alone has 4,673 lights, and the ones past the cap were never drawn
    public const int Max = 16384;
    private static readonly Instance[] Staged = new Instance[Max];
    private static int _count;

    private static bool _failed, _built, _strayTarget;
    private static VkShaderModule _vert, _frag;
    private static ShaderStages? _stages;
    private static VkPipelineLayout _layout;
    private static VkPipeline _pipeline;
    private static VkSampleCountFlags _samples;
    private static BufferEx[] _buffers = [];
    private static MappedMemory[] _maps = [];

    public static bool Failed => _failed;
    public static int Drawn { get; private set; }
    public static string State => _failed ? "failed, see the log" : _built ? $"drawing {Drawn}" : "not built yet";

    /// <summary>Empties the list for the frame being prepared.</summary>
    public static void Clear() => _count = 0;

    /// <summary>Adds one light to the frame being prepared. Past the limit it is dropped.</summary>
    public static void Add(in float3 posEgo, float radiusM, in float3 color, float minPx)
    {
        if (_count >= Max) return;
        Staged[_count].PosRadius = new float4(posEgo.X, posEgo.Y, posEgo.Z, radiusM);
        Staged[_count].ColorMin = new float4(color.X, color.Y, color.Z, minPx);
        _count++;
    }

    [HarmonyPatch(typeof(StaticObjectRenderer), "WriteCommandsColor")]
    private static class AfterStaticObjects
    {
        [HarmonyPostfix]
        private static void Postfix(CommandBuffer commandBuffer, IViewport viewport, int frameIndex, StaticObjectModel.DrawBucket bucket)
        {
            if (bucket != StaticObjectModel.DrawBucket.Blended || !ReferenceEquals(viewport, Program.MainViewport)) return;
            Drawn = 0;
            if (_failed || _count == 0) return;
            try
            {
                Draw(commandBuffer, viewport, frameIndex);
            }
            catch (Exception e)
            {
                _failed = true;
                Log.Error($"light points switched off: {e}");
            }
        }
    }

    private static void Draw(CommandBuffer cmd, IViewport viewport, int frameIndex)
    {
        Renderer renderer = Program.GetRenderer();
        RenderTarget target = Program.OffscreenTarget;
        if (renderer is null || target is null) return;
        // The pipeline is made for the picture the pass is drawing into. The main view's own target is that
        // picture (the game attaches it to the view); if a game version ever parts them, draw nothing.
        if (!ReferenceEquals(viewport.OffscreenTarget, target))
        {
            if (!_strayTarget) Log.Warn("light points: the main view is not drawn into the game's main picture; not drawing");
            _strayTarget = true;
            return;
        }
        if (!_built) Build(renderer);
        if (_pipeline.IsNull() || target.Samples != _samples) Pipeline(renderer, target);

        int slot = (int)((uint)frameIndex % (uint)_buffers.Length);
        Staged.AsSpan(0, _count).CopyTo(_maps[slot].AsSpan<Instance>());

        cmd.BindPipeline(VkPipelineBindPoint.Graphics, _pipeline);
        Program.SetViewport(cmd);
        VkDescriptorSet global = GlobalShaderBindings.DescriptorSet(viewport.ShaderSlot);
        cmd.BindDescriptorSets(VkPipelineBindPoint.Graphics, _layout, 0, new ReadOnlySpan<VkDescriptorSet>(in global), default(Span<ByteSize32>));
        cmd.BindVertexBuffer(0, _buffers[slot].VkBuffer);
        cmd.Draw(4, _count, 0, 0);
        Drawn = _count;
    }

    /// <summary>The shaders, the layout and a buffer of instances for each frame the game keeps in flight. Once.</summary>
    private static void Build(Renderer renderer)
    {
        // Named as files in the game's shader folder: the compiler looks for an #include beside the file
        // that asks for it (Brutal.ShaderC, ShaderC.Callbacks.ResolveInternal).
        string root = Path.Combine(Path.GetDirectoryName(typeof(Program).Assembly.Location) ?? "", "Content", "Core", "Shaders");
        if (!File.Exists(Path.Combine(root, "Common", "Global.glsl")))
            throw new FileNotFoundException($"the game's Common/Global.glsl is not under {root}");
        CompileOptions options = ShaderCompilerResolve.GetCompileOptionsWithIncludeCallback();
        _vert = ShaderModuleUtils.FromString(renderer.Device, Encoding.UTF8.GetBytes(LightPointShaders.Vert), VkShaderStageFlags.VertexBit,
            options, Encoding.UTF8.GetBytes(Path.Combine(root, "LaunchCatapult_LightPoint.vert")));
        _frag = ShaderModuleUtils.FromString(renderer.Device, Encoding.UTF8.GetBytes(LightPointShaders.Frag), VkShaderStageFlags.FragmentBit,
            options, Encoding.UTF8.GetBytes(Path.Combine(root, "LaunchCatapult_LightPoint.frag")));

        Span<VkPipelineShaderStageCreateInfo> stages = stackalloc VkPipelineShaderStageCreateInfo[2];
        stages[0] = new VkPipelineShaderStageCreateInfo();
        stages[0].Name = Presets.Entrypoint.Main;
        stages[0].Stage = VkShaderStageFlags.VertexBit;
        stages[0].Module = _vert;
        stages[1] = new VkPipelineShaderStageCreateInfo();
        stages[1].Name = Presets.Entrypoint.Main;
        stages[1].Stage = VkShaderStageFlags.FragmentBit;
        stages[1].Module = _frag;
        _stages = new ShaderStages(renderer.Device, stages, null, ownsModules: true);

        VkDescriptorSetLayout global = GlobalShaderBindings.DescriptorSetLayout;
        _layout = renderer.Device.CreatePipelineLayout(new ReadOnlySpan<VkDescriptorSetLayout>(in global), default(ReadOnlySpan<VkPushConstantRange>), null);

        int frames = Math.Max(renderer.MaxFramesInFlight, 3);
        _buffers = new BufferEx[frames];
        _maps = new MappedMemory[frames];
        for (int i = 0; i < frames; i++)
        {
            _buffers[i] = renderer.Allocator.CreateBuffer(new BufferEx.CreateInfo
            {
                Name = "LaunchCatapultLightPoints",
                BufferUsage = VkBufferUsageFlags.VertexBufferBit,
                BufferSize = ByteSize.Of<Instance>(Max),
                AllocRequiredProperties = VkMemoryPropertyFlags.HostVisibleBit | VkMemoryPropertyFlags.HostCoherentBit,
            });
            _maps[i] = _buffers[i].Map();
        }
        _built = true;
        Log.Info($"light points: shaders compiled, {frames} buffers of {Max} lights");
    }

    /// <summary>The pipeline, for the picture the main view is drawn into. Again when its sample count changes.</summary>
    private static void Pipeline(Renderer renderer, RenderTarget target)
    {
        if (!_pipeline.IsNull())
        {
            renderer.Device.WaitIdle();
            renderer.Device.DestroyPipeline(_pipeline, null);
            _pipeline = default;
        }
        var assembly = new VkPipelineInputAssemblyStateCreateInfo();
        assembly.Topology = VkPrimitiveTopology.TriangleStrip;
        var raster = new VkPipelineRasterizationStateCreateInfo();
        raster.CullMode = VkCullModeFlags.None;
        raster.FrontFace = VkFrontFace.CounterClockwise;
        raster.PolygonMode = VkPolygonMode.Fill;
        raster.LineWidth = 1f;
        using VertexInput input = new VertexInput(1, 2).AddBindingWithAttributes<Instance>(0, 0, VkVertexInputRate.Instance);

        var info = new VkGraphicsPipelineCreateInfo();
        info.RenderPass = VkRenderPass.NullHandle;
        info.Layout = _layout;
        info.StageCount = _stages!.Count;
        info.Stages = _stages;
        info.DynamicState = renderer.DynamicStateInfo;
        info.ViewportState = renderer.ViewportState;
        info.VertexInputState = input;
        info.InputAssemblyState = &assembly;
        info.RasterizationState = &raster;
        // tested against the scene's depth and added to its colour; no depth written
        info.DepthStencilState = RenderingPresets.ReverseZDepthStencil.DepthTestNoWrite;
        info.ColorBlendState = RenderingPresets.BlendState.BlendAdditive;
        target.SetupGraphicsPipeline(ref info);
        _pipeline = renderer.Device.CreateGraphicsPipeline(PipelineCaches.Shared, info, null);
        _samples = target.Samples;
        Log.Info($"light points: pipeline built for {_samples} samples");
    }
}
