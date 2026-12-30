#version 440
// 相机矩阵含当前后端的裁剪空间校正，比例仅用于屏幕图元。
layout(std140, binding = 0) uniform View {
    mat4 projection;
    vec4 pixel;
    vec4 depth;
} params;
layout(location = 0) in vec4 color;
layout(location = 1) in vec2 local;
layout(location = 2) in vec2 sizeMode;
layout(location = 0) out vec4 result;

void main()
{
    float r = sizeMode.x;
    vec2 offset = abs(local);
    float t = sizeMode.y < -1.5 ? offset.x + offset.y
            : sizeMode.y < -0.5 ? max(offset.x, offset.y) : length(local);
    float coverage = 1.0 - smoothstep(r - 0.5 * params.pixel.z, r + 0.5 * params.pixel.z, t);
    if (coverage <= 0.0 || r <= 0.0 || color.a <= 0.0)
        discard;
    vec2 uv = local / r;
    float h = sqrt(max(0.0, 1.0 - dot(uv,uv)));
    float light = sizeMode.y > 0.0 ? 0.77 + 0.32 * max(0.0, dot(vec3(uv, h), vec3(-0.4, 0.5, 0.76))) : 1.0;
    float alpha = color.a * coverage;
    result = vec4(color.rgb * light * alpha, alpha);
    gl_FragDepth = max(0.0, gl_FragCoord.z - h * r * params.depth.x * max(0.0, sizeMode.y));
}
