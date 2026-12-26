#version 440
layout(location=0) in vec3 xyz;
layout(location=1) in vec3 color;
layout(location=2) in vec3 normal;
layout(location=3) in vec4 c0;
layout(location=4) in vec4 c1;
layout(location=5) in vec4 c2;
layout(location=6) in vec4 c3;
layout(location=7) in vec4 tint;
layout(location=8) in vec4 light;
layout(location=0) out vec3 rgb;

void main()
{
    gl_Position = mat4(c0, c1, c2, c3) * vec4(xyz, 1.);
    float diffuse = 0.35 + 0.65 * abs(dot(normal, light.xyz));
    rgb = mix(tint.rgb, color, tint.a) * diffuse;
}
