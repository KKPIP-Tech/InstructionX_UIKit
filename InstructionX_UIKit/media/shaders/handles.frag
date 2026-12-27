#version 440
layout(location=0) in vec4 local;
layout(location=1) in vec2 source;
layout(location=2) in vec2 style;
layout(location=0) out vec4 result;
layout(std140, binding=0) uniform Stroke {
    vec4 project;
    vec4 translate;
    vec4 screen;
    vec4 sourceOrigin;
    vec4 sourceSteps;
    vec4 crop;
    vec4 ink;
    vec4 paper;
} params;

void main() {
    if (any(lessThan(source, params.crop.xy)) || any(greaterThanEqual(source, params.crop.zw))) discard;
    float distancePx = length(vec2(local.x-clamp(local.x, 0., local.z), local.y));
    float alpha = clamp(local.w+.5-distancePx, 0., 1.);
    float inner = clamp(style.x+.5-distancePx, 0., 1.);
    vec4 tone = mix(params.ink, params.paper, mix(inner, 1.-inner, style.y));
    alpha *= tone.a;
    result = vec4(tone.rgb*alpha, alpha);
}
