#version 440
// 端点使用源像素。线宽和手柄直径在物理像素中计算，缩放时保持逻辑尺寸。
layout(location=0) in vec2 corner;
layout(location=1) in vec4 ends;
layout(location=2) in float kind;
layout(location=0) out vec4 local;
layout(location=1) out vec2 source;
layout(location=2) out vec2 style;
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

vec2 pixel(vec2 p) {
    return params.translate.xy + p.x * params.project.xy + p.y * params.project.zw;
}

void main() {
    vec2 a = pixel(ends.xy);
    vec2 d = pixel(ends.zw) - a;
    float len = length(d);
    vec2 u = len > .00001 ? d/len : vec2(1., 0.);
    float dpr = params.translate.z;
    float outer = 1.5;
    float inner = .75;
    float reverse = 0.;
    if (kind > 3.5) {
        outer = .7;
        inner = -1.;
    } else if (kind > 2.5) {
        outer = 4.7;
        inner = -1.;
    } else if (kind > 1.5) {
        outer = 6.;
        inner = 4.;
        reverse = 1.;
    } else if (kind > .5) {
        outer = 4.2;
        inner = 2.8;
    }
    float range = outer*dpr+1.;
    vec2 q = vec2(corner.x * (len + 2.*range) - range, corner.y * range);
    vec2 pos = a + u*q.x + vec2(-u.y, u.x)*q.y;
    vec2 uv = pos*params.screen.zw;
    source = params.sourceOrigin.xy+params.sourceSteps.xy*uv.x+params.sourceSteps.zw*uv.y;
    gl_Position = vec4(uv.x*2.-1., (1.-uv.y*2.)*params.translate.w, 0., 1.);
    local = vec4(q, len, outer*dpr);
    style = vec2(inner*dpr, reverse);
}
