#version 440
layout(location=0) in vec3 point;
layout(location=1) in vec3 colour;
layout(location=2) in float intensity;
#ifdef QUAD
layout(location=3) in vec2 corner;
#endif
layout(location=0) out vec3 rgb;
layout(std140, binding=0) uniform Scene {
    mat4 clip;
    vec4 height;
    vec4 sizeMode;
    vec4 palette[5];
} scene;

void main()
{
    gl_Position = scene.clip * vec4(point, 1.0);
#ifdef QUAD
    gl_Position.xy += corner * scene.sizeMode.xy;
#endif
    float t = scene.sizeMode.z == 1.0 ? intensity*scene.height.x+scene.height.y
                                      : dot(scene.height, vec4(point, 1.0));
    float weight = clamp(t, 0.0, 1.0) * 4.0;
    int j = min(int(weight), 3);
    rgb = mix(scene.palette[j].rgb, scene.palette[j+1].rgb, weight - float(j));
    if (scene.sizeMode.z == 2.0) rgb = scene.palette[2].rgb;
    if (scene.sizeMode.z == 3.0) rgb = colour;
}
