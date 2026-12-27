#version 440
layout(location=0) in vec2 coord;
layout(location=1) in vec2 coordB;
layout(location=2) in float positionX;
layout(location=0) out vec4 color;

layout(std140, binding=0) uniform Video {
    vec4 origin;
    vec4 steps;
    vec4 crop;
    vec4 range;
    vec4 convert;
    vec4 backdrop;
    vec4 other;
    vec4 stepsB;
    vec4 cropB;
    vec4 rangeB;
    vec4 convertB;
    vec4 compare;
} params;
layout(binding=1) uniform sampler2D imagePlane;
layout(binding=2) uniform sampler2D uvPlane;
layout(binding=3) uniform sampler2D imageB;
layout(binding=4) uniform sampler2D uvB;

bool insideFrame(vec2 uv, vec4 rect) {
    return all(greaterThanEqual(uv, rect.xy)) && all(lessThan(uv, rect.zw));
}

vec3 expandYuv(float luma, vec2 uv, vec4 limits, vec4 coeff) {
    float y = (luma - limits.x) * limits.y;
    vec2 cbcr = (uv - limits.z) * limits.w;
    vec3 rgb = vec3(coeff.x * cbcr.y, dot(coeff.yz, cbcr), coeff.w * cbcr.x) + vec3(y);
    return clamp(rgb, 0., 1.);
}

vec4 valueA() {
    vec4 rgba = texture(imagePlane, coord);
    if (params.origin.w < .5) return rgba;
    return vec4(expandYuv(rgba.r, texture(uvPlane, coord).rg, params.range, params.convert), 1.);
}

vec4 valueB() {
    vec4 rgba = texture(imageB, coordB);
    if (params.other.w < .5) return rgba;
    return vec4(expandYuv(rgba.r, texture(uvB, coordB).rg, params.rangeB, params.convertB), 1.);
}

vec3 toLinear(vec3 rgb, float tr) {
    if (tr < .5) return rgb;
    if (tr < 1.5)
        return mix(rgb / 12.92, pow(max(vec3(0.), (rgb+.055)/1.055), vec3(2.4)), step(vec3(.04045), rgb));
    return mix(rgb / 4.5, pow(max(vec3(0.), (rgb+.099)/1.099), vec3(1./.45)), step(vec3(.081), rgb));
}

void main() {
    bool a = insideFrame(coord, params.crop);
    bool b = insideFrame(coordB, params.cropB);
    color = params.backdrop;
    if (params.compare.y > 1.5) {
        if (a && b) {
            vec4 first = valueA();
            vec4 second = valueB();
            vec3 diff = abs(toLinear(first.rgb, params.compare.z) - toLinear(second.rgb, params.compare.w));
            color = vec4(mix(params.backdrop.rgb, diff, min(first.a, second.a)), 1.);
        }
    } else if (params.compare.y < .5 || positionX < params.compare.x) {
        if (a) {
            vec4 pixel = valueA();
            color = vec4(mix(params.backdrop.rgb, pixel.rgb, pixel.a), 1.);
        }
    } else if (b) {
        vec4 pixel = valueB();
        color = vec4(mix(params.backdrop.rgb, pixel.rgb, pixel.a), 1.);
    }
}
