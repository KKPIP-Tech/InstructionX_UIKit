#version 440
layout(location = 0) in vec3 normal;
layout(location = 1) in vec4 rgba;
layout(location = 2) in vec2 texcoord;
layout(location = 3) in float distanceToClip;
layout(location = 0) out vec4 outColor;
layout(std140, binding = 0) uniform Surface {
    mat4 mvp;
    mat4 normalBasis;
    vec4 plane;
    vec4 tint;
    vec4 mode;
    vec4 wire;
} surface;
layout(binding = 1) uniform sampler2D diffuseMap;

void main()
{
    if (distanceToClip < 0.0)
        discard;
    vec4 base = surface.mode.x > 0.5 ? rgba : surface.tint;
    if (surface.mode.y > 0.5)
        base *= texture(diffuseMap, texcoord);
    if (surface.mode.w > 0.0) {
        base = surface.wire;
    } else if (dot(normal, normal) > 1e-10) {
        vec3 n = normalize(normal);
        if (n.z > 0.0)
            n = -n;
        vec3 light = normalize(vec3(-0.32, 0.58, -1.0));
        vec3 halfAngle = normalize(light + vec3(0., 0., -1.));
        float specular = 0.16 * pow(max(dot(n, halfAngle), 0.0), 28.0);
        base.rgb = base.rgb * (0.38 + 0.67 * max(dot(n, light), 0.0)) + specular;
    }
    float alpha = clamp(surface.mode.z * base.a, 0.0, 1.0);
    if (alpha <= 0.0)
        discard;
    outColor = vec4(clamp(base.rgb, 0.0, 1.0) * alpha, alpha);
}
