#version 440
// 全屏三角形和参数布局与回波视口共用。查表保留非等距距离、时次和缺测列。
layout(location = 0) in vec2 position;
layout(location = 0) out vec4 result;
layout(std140, binding = 0) uniform Projection {
    vec4 screen;
    vec4 region;   // 主区的左上角与尺寸
    vec4 axis;     // 可选的第二舷
    vec4 angles;   // 索引纹理长度、第二舷的列起点
    vec4 scan;     // 列数、行数、斜纹周期与宽度
    vec4 base;
    vec4 surround;
    vec4 zero;
    vec4 weak;
    vec4 mediumEcho;
    vec4 strong;
    vec4 peak;
    vec4 missing;
    vec4 blocked;
} params;
layout(binding = 1) uniform sampler2D echoes;
layout(binding = 2) uniform sampler2D indices;

bool insideRect(vec2 p, vec2 size)
{
    return all(greaterThanEqual(p, vec2(0.0))) && all(lessThan(p, size));
}

float decodeIndex(vec2 components)
{
    return dot(floor(components * 255.0 + 0.5), vec2(1.0, 256.0));
}

vec4 levelColor(float level, vec2 pixel)
{
    if (level < 0.5) return params.zero;
    if (level < 1.5) return params.weak;
    if (level < 2.5) return params.mediumEcho;
    if (level < 3.5) return params.strong;
    if (level < 4.5) return params.peak;
    float phase = mod(pixel.x + pixel.y, params.scan.z);
    return phase < params.scan.w ? params.missing : params.surround;
}

void main()
{
    result = params.base;
    vec2 pixel = floor(position) - params.region.xy;
    float start = 0.0;
    if (!insideRect(pixel, params.region.zw)) {
        pixel = floor(position) - params.axis.xy;
        if (!insideRect(pixel, params.axis.zw)) return;
        start = params.angles.y;
    }
    vec2 uv = (vec2(pixel.x + start, pixel.y) + 0.5) / params.angles.x;
    float column = decodeIndex(texture(indices, vec2(uv.x, 0.5)).rg);
    float row = decodeIndex(texture(indices, vec2(uv.y, 0.5)).ba);
    float level = 255.0;
    if (column < params.scan.x && row < params.scan.y)
        level = texture(echoes, (vec2(column, row) + 0.5) / params.scan.xy).r * 255.0;
    result.rgb = mix(result.rgb, levelColor(level, pixel).rgb, params.screen.w);
}
