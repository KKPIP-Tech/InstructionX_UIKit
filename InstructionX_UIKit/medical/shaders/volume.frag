#version 440
// 源级位深用于采样，反相只作用于最终显示。
layout(location = 0) in vec3 coord;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform Plane {
    vec4 source;  // 纵轴方向、无符号偏置、斜率、截距
    vec4 windowing;
    vec4 origin;
    vec4 xStep;
    vec4 yStep;
    vec4 background;
} params;
layout(binding = 1) uniform sampler3D imageData;

void main()
{
    if (any(lessThan(coord, vec3(0.0))) || any(greaterThan(coord, vec3(1.0)))) {
        fragColor = params.background;
        return;
    }
    vec4 sampleValue = texture(imageData, coord.xyz);
    float encoding = params.origin.w;
    if (encoding == 2.0) {
        vec3 color = params.windowing.z > 0.5 ? vec3(1.0) - sampleValue.rgb : sampleValue.rgb;
        fragColor = mix(params.background, vec4(color, 1.0), sampleValue.a);
        return;
    }
    if ((encoding == 1.0 || encoding == 4.0) && sampleValue.g < 0.99999) {
        fragColor = params.background;
        return;
    }
    float raw = sampleValue.r;
    if (encoding < 3.0) {
        raw *= 65535.0;
        if (params.windowing.w < 0.5) raw = floor(raw + 0.5);
    }
    float value = (raw - params.source.y) * params.source.z + params.source.w;
    float lum = params.windowing.y > 0.0
        ? clamp((value - params.windowing.x) / params.windowing.y + 0.5, 0.0, 1.0)
        : (value > params.windowing.x ? 1.0 : 0.0);
    if (params.windowing.z > 0.5) lum = 1.0 - lum;
    fragColor = vec4(vec3(lum), 1.0);
}
