#version 440
// 相机矩阵含当前后端的裁剪空间校正，比例仅用于屏幕图元。
layout(std140, binding = 0) uniform View {
    mat4 projection;
    vec4 pixel;
    vec4 depth;
} params;
layout(location = 0) in vec4 color;
layout(location = 1) in vec4 local;
layout(location = 2) in float pattern;
layout(location = 0) out vec4 result;
void main()
{
    float dist = length(vec2(local.x - clamp(local.x, 0.0,local.z), local.y));
    float r = local.w;
    if (pattern > 0.0 && mod(local.x, (pattern + 2.0)*2.0*r) > pattern*2.0*r)
        discard;
    float a = color.a * (1.0 - smoothstep(r-.5*params.pixel.z, r+.5*params.pixel.z, dist));
    if (a <= 0.0 || r <= 0.0)
        discard;
    result = vec4(a * color.rgb, a);
}
