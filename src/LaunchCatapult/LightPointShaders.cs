namespace LaunchCatapult;

/// <summary>
/// The two shaders that draw a light as a glowing point (LightPoints.cs). They are compiled from these
/// strings when the first light is drawn, with the game's own compiler, under a file name inside the
/// game's shader folder, so that "Common/Global.glsl" (the camera block every game shader reads) is
/// found beside it. tools/ShaderCheck compiles both without starting the game.
///
/// One instance is one light: where it is, relative to the camera, how big its glow is in metres, the
/// colour it adds to the picture and the smallest size in pixels it may shrink to. A light far away is
/// smaller than a pixel; drawn at its true size it would flicker in and out between pixels, so it keeps
/// a floor of a pixel or two and the code that fills the instances dims it with distance instead.
/// </summary>
internal static class LightPointShaders
{
    public const string Vert = """
        #version 450
        #include "Common/Global.glsl"

        layout (location = 0) in vec4 inPosRadius;      // xyz: metres from the camera; w: glow radius, metres
        layout (location = 1) in vec4 inColorMin;       // rgb: colour added at the middle; a: smallest radius, pixels

        layout (location = 0) out vec3 outColor;
        layout (location = 1) out vec2 outUv;

        const float MAX_RADIUS_PX = 160.0;

        void main()
        {
            vec2 corner = vec2(float(gl_VertexIndex & 1), float(gl_VertexIndex >> 1)) * 2.0 - 1.0;
            vec4 clip = global.camera.viewProjection * vec4(inPosRadius.xyz, 1.0);
            float halfHeightPx = 0.5 * float(global.camera.screenHeight);
            float projected = inPosRadius.w * abs(global.camera.projection[1][1]) * halfHeightPx / max(clip.w, 1e-3);
            float radiusPx = clamp(projected, inColorMin.a, MAX_RADIUS_PX);
            vec2 pixel = vec2(2.0 / float(global.camera.screenWidth), 2.0 / float(global.camera.screenHeight));
            clip.xy += corner * radiusPx * pixel * clip.w;
            gl_Position = clip;
            outColor = inColorMin.rgb;
            outUv = corner;
        }
        """;

    public const string Frag = """
        #version 450

        layout (location = 0) in vec3 inColor;
        layout (location = 1) in vec2 inUv;

        layout (location = 0) out vec4 outColor;

        void main()
        {
            float r2 = dot(inUv, inUv);
            if (r2 >= 1.0)
                discard;
            float r = sqrt(r2);
            // a bright middle a fifth of the radius wide, and a faint skirt that reaches nothing at the rim
            float core = exp(-r2 * 28.0);
            float skirt = (1.0 - r) * (1.0 - r) * (1.0 - r) * 0.22;
            outColor = vec4(inColor * (core + skirt), 1.0);
        }
        """;
}
