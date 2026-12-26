#version 440
// 使用左上角为零的归一化目标坐标。
layout(location = 0) in vec2 uv;
layout(location = 0) out vec3 coord;
layout(std140, binding = 0) uniform Plane {
    vec4 source;  // 纵轴方向、无符号偏置、斜率、截距
    vec4 windowing;
    vec4 origin;
    vec4 xStep;
    vec4 yStep;
    vec4 background;
} params;

void main()
{
    vec2 pt = uv * 2.0 - 1.0;
    gl_Position = vec4(pt.x, -pt.y * params.source.x, 0.0, 1.0);
    coord = params.origin.xyz + params.xStep.xyz * uv.x + params.yStep.xyz * uv.y;
}
