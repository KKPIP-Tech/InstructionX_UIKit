#version 440
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 direction;
layout(location = 2) in vec4 color;
layout(location = 3) in vec2 uv;
layout(location = 0) out vec3 normal;
layout(location = 1) out vec4 rgba;
layout(location = 2) out vec2 texcoord;
layout(location = 3) out float distanceToClip;
layout(std140, binding = 0) uniform Surface {
    mat4 mvp;
    mat4 normalBasis;
    vec4 plane;
    vec4 tint;
    vec4 mode;
    vec4 wire;
} surface;

void main()
{
    gl_Position = surface.mvp * vec4(position, 1.0);
    gl_Position.z -= surface.mode.w * gl_Position.w;
    normal = mat3(surface.normalBasis) * direction;
    rgba = color;
    texcoord = vec2(uv.x, 1.0 - uv.y);
    distanceToClip = dot(surface.plane, vec4(position, 1.0));
}
