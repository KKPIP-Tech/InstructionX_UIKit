#version 440
// 极坐标投影逐个设备像素执行。回波与掩码在同一单通道纹理中，最近邻取样。
layout(location = 0) in vec2 position;
layout(location = 0) out vec4 result;
layout(std140, binding = 0) uniform Projection {
    vec4 screen;    // 宽、高、纵轴方向、内容不透明度
    vec4 region;    // 回波图左上角和物理尺寸
    vec4 axis;      // 极点、扫描半径、裁剪半径
    vec4 angles;    // 屏幕偏转、首束、末束、方向（全周为零）
    vec4 scan;      // 门数、束数、纹理周期、斜纹宽度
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
layout(binding = 2) uniform sampler2D backdrop;

vec4 levelColor(float level, vec2 pixel)
{
    if (level < 0.5) return params.zero;
    if (level < 1.5) return params.weak;
    if (level < 2.5) return params.mediumEcho;
    if (level < 3.5) return params.strong;
    if (level < 4.5) return params.peak;
    bool missing = level > 254.5;
    float phase = pixel.x + (missing ? pixel.y : -pixel.y);
    if (mod(phase, params.scan.z) >= params.scan.w) return params.zero;
    return missing ? params.missing : params.blocked;
}

// 将斜率归约到 ±tan(π/8)，避免不同后端的 atan 近似在细波束边界产生偏移。
float bearing(vec2 offset)
{
    vec2 d = abs(offset);
    if (max(d.x, d.y) == 0.0) return 180.0;
    float t = min(d.x, d.y) / max(d.x, d.y);
    bool steep = t > 0.41421356237;
    if (steep) t = (t - 1.0) / (t + 1.0);
    float z = t * t;
    float s = 1.0 / 17.0;
    s = -1.0 / 15.0 + z * s;
    s =  1.0 / 13.0 + z * s;
    s = -1.0 / 11.0 + z * s;
    s =  1.0 / 9.0 + z * s;
    s = -1.0 / 7.0 + z * s;
    s =  1.0 / 5.0 + z * s;
    s = -1.0 / 3.0 + z * s;
    float angle = degrees(t * (1.0 + z * s));
    if (steep) angle += 45.0;
    if (d.x > d.y) angle = 90.0 - angle;
    if (offset.y > 0.0) angle = 180.0 - angle;
    return offset.x < 0.0 ? -angle : angle;
}

void main()
{
    vec2 center = floor(position) + 0.5;
    vec2 pixel = center - params.region.xy;
    bool overlay = params.zero.a < 0.5;
    result = overlay ? texture(backdrop, center / params.screen.xy) : params.base;
    if (any(lessThan(pixel, vec2(0.0))) || any(greaterThanEqual(pixel, params.region.zw))) return;
    vec2 delta = center - params.axis.xy;
    float dist = length(delta);
    float clipAlpha = params.axis.w > 0.0 ? clamp(params.axis.w + 0.5 - dist, 0.0, 1.0) : 1.0;
    if (clipAlpha <= 0.0) return;
    if (!overlay) result = mix(params.base, params.surround, clipAlpha);
    if (dist > params.axis.z) return;
    float az = bearing(delta);
    float angle = az - params.angles.x;
    float row;
    if (params.angles.w == 0.0) {
        if (angle < 0.0) angle += 360.0;
        row = floor(angle * params.scan.y / 360.0 + 0.5);
        if (row >= params.scan.y) row = 0.0;
    } else {
        angle *= params.angles.w;
        float middle = 0.5 * (params.angles.y + params.angles.z);
        if (angle >= middle + 180.0) angle -= 360.0;
        if (angle < middle - 180.0) angle += 360.0;
        if (angle < params.angles.y || angle > params.angles.z) return;
        row = floor((angle - params.angles.y) / (params.angles.z - params.angles.y)
                    * (params.scan.y - 1.0) + 0.5);
    }
    float col = min(params.scan.x - 1.0, floor(dist / params.axis.z * params.scan.x));
    float level = texture(echoes, (vec2(col, row) + 0.5) / params.scan.xy).r * 255.0;
    vec4 color = levelColor(level, floor(pixel));
    result.rgb = mix(result.rgb, color.rgb, params.screen.w * color.a * clipAlpha);
}
