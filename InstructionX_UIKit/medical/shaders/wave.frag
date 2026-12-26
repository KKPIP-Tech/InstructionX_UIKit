#version 440
// 亚像素覆盖取有限线段的最短距离，保留圆头、圆角和抗锯齿。
layout(location = 0) in vec4 local;
layout(location = 1) in vec4 color;
layout(location = 2) in float spacing;
layout(location = 0) out vec4 result;

void main()
{
    vec2 delta = vec2(local.x - clamp(local.x, 0., local.z), local.y);
    if (spacing > 0.) {
        float pos = min(max(local.x, 0.), local.z);
        float v = mod(pos, 6.0 * spacing);
        float r = min(pos - v + 4.0 * spacing, local.z);
        float gap = max(0., local.x - r);
        if (pos - v + 6. * spacing < local.z)
            gap = min(gap, pos - v + 6. * spacing - local.x);
        delta.x = max(abs(delta.x), gap);
    }
    float alpha = clamp(local.w + 0.5 - length(delta), 0., 1.)*color.a;
    result = vec4(color.rgb * alpha, alpha);
}
