#version 440
layout(std140, binding=0) uniform Segments {
    vec4 source;
    vec4 flags;
    vec4 extent;
    vec4 projection[3];
    vec4 regions[48];
    vec4 palette[128];
} params;
layout(location=0) in vec2 uv;
layout(location=0) out vec2 sceneUV;
void main()
{
    vec2 p = 2.0*uv-1.0;
    gl_Position = vec4(p.x, -p.y*params.source.x, 0.0, 1.0);
    sceneUV = uv;
}
