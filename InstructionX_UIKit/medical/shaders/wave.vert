#version 440
// 每个实例取相邻两点，圆端点和接缝按实际像素计算。
layout(location = 0) in vec2 corner;
layout(location = 1) in vec4 tone;
layout(location = 2) in vec2 startPoint;
layout(location = 4) in float opacity;
layout(location = 3) in vec2 endPoint;
layout(location = 0) out vec4 local;
layout(location = 1) out vec4 color;
layout(location = 2) out float spacing;
layout(std140, binding = 0) uniform Screen {
    vec4 transform;
} params;

void main()
{
    vec2 delta = endPoint - startPoint;
    float len = length(delta);
    vec2 u = len > 0.00001 ? delta / len : vec2(1., 0.);
    float radius = abs(tone.a);
    float edge = radius + 0.5;
    vec2 d = vec2(corner.x * (len + 2. * edge) - edge, corner.y * edge);
    vec2 pixel = startPoint + u * d.x + vec2(-u.y, u.x) * d.y;
    gl_Position = vec4(pixel * params.transform.xy + params.transform.zw, 0., 1.);
    local = vec4(d, len, radius);
    spacing = tone.a < 0.0 ? 2.0 * radius : 0.0;
    color = vec4(tone.rgb, opacity);
}
