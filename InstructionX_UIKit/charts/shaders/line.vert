#version 440
// 像素位置由共用采样器提供，纵轴方向来自 Qt 当前后端。
layout(location = 0) in vec2 position;
layout(location = 1) in vec4 distances;
layout(location = 0) out vec4 local;
layout(location = 1) out vec4 color;
layout(std140, binding = 0) uniform Line {
    vec4 transform;
    vec4 stroke;
} params;

void main()
{
    vec2 ndc = position * params.transform.xy + params.transform.zw;
    gl_Position = vec4(ndc, 0.0, 1.0);
    local = distances;
    color = params.stroke;
}
