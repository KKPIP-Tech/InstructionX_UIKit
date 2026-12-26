#version 440
layout(location=0) in vec4 point;
layout(location=1) in vec3 colour;
#ifdef QUAD
layout(location=2) in vec2 corner;
#endif
layout(location=0) out vec3 rgb;
layout(std140, binding=0) uniform Scene {
    mat4 clip;
    vec4 height;
    vec4 sizeMode;
    vec4 low;
    vec4 mid;
    vec4 high;
} scene;

void main()
{
    gl_Position = scene.clip * vec4(point.xyz, 1.0);
#ifdef QUAD
    gl_Position.xy += corner * scene.sizeMode.xy;
#endif
    float t = scene.sizeMode.z == 1.0 ? point.w : dot(scene.height, vec4(point.xyz, 1.0));
    float weight = clamp(t, 0.0, 1.0) * 2.0;
    rgb = mix(mix(scene.low.rgb, scene.mid.rgb, min(weight, 1.0)),
              scene.high.rgb, max(weight - 1.0, 0.0));
    if (scene.sizeMode.z == 2.0) rgb = scene.mid.rgb;
    if (scene.sizeMode.z == 3.0) rgb = colour;
}
