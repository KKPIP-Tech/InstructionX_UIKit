#version 440
layout(location=0) in vec2 coord;
layout(location=0) out vec4 color;

layout(std140, binding=0) uniform Video {
    vec4 origin;
    vec4 steps;
    vec4 crop;
    vec4 range;
    vec4 convert;
    vec4 backdrop;
} params;
layout(binding=1) uniform sampler2D imagePlane;
layout(binding=2) uniform sampler2D uvPlane;

void main() {
    if (any(lessThan(coord, params.crop.xy)) || any(greaterThanEqual(coord, params.crop.zw))) {
        color = params.backdrop;
        return;
    }
    vec4 sample0 = texture(imagePlane, coord);
    if (params.origin.w < 0.5) {
        color = vec4(mix(params.backdrop.rgb, sample0.rgb, sample0.a), 1.);
        return;
    }
    float y = (sample0.r - params.range.x) * params.range.y;
    vec2 cbcr = (texture(uvPlane, coord).rg - params.range.z) * params.range.w;
    vec3 rgb = vec3(params.convert.x * cbcr.y, dot(params.convert.yz, cbcr),
                    params.convert.w * cbcr.x) + vec3(y);
    color = vec4(clamp(rgb, 0., 1.), 1.);
}
