#version 440
layout(std140, binding = 0) uniform Sections {
    vec4 source;
    vec4 windowing;
    vec4 background;
    vec4 info;
    vec4 regions[48];
    vec4 nodes[128];
} params;
layout(location = 0) in vec2 uv;
layout(location = 0) out vec2 sceneUV;

void main()
{
    vec2 pt = 2.0 * uv - 1.0;
    gl_Position = vec4(pt.x, -pt.y * params.source.x, 0.0, 1.0);
    sceneUV = uv;
}
