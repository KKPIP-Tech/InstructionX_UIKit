#version 440
// 按到有限线段的距离计算圆端帽与边缘覆盖率，输出预乘颜色。
layout(location = 0) in vec4 local;
layout(location = 1) in vec4 color;
layout(location = 0) out vec4 result;

void main()
{
    float dx = local.x - clamp(local.x, 0.0, local.z);
    float distanceToLine = length(vec2(dx, local.y));
    float coverage = clamp(local.w + 0.5 - distanceToLine, 0.0, 1.0);
    float alpha = color.a * coverage;
    result = vec4(color.rgb * alpha, alpha);
}
