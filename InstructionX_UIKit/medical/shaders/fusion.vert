#version 440
layout(std140, binding=0) uniform Composite {
    vec4 source;
    vec4 windowing;
    vec4 info;
    vec4 lens;
    vec4 tint;
    vec4 regions[16];
} params;
layout(location=0) in vec2 uv;
layout(location=0) out vec2 sceneUV;
void main()
{
    vec2 p = 2.0*uv-1.0;
    gl_Position = vec4(p.x, -p.y*params.source.x, 0.0, 1.0);
    sceneUV = uv;
}
