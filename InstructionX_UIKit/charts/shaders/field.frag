#version 440
// 数值、有效位和色表独立采样。先在标量域内插，再查表。
#extension GL_GOOGLE_include_directive : enable
#include "colors.glsl"

layout(binding = 1) uniform sampler2D rawData;
layout(binding = 2) uniform sampler2D validity;
layout(location = 0) in vec2 position;
layout(location = 0) out vec4 color;

vec2 sampleAt(ivec2 ij)
{
    return vec2(texelFetch(rawData,ij,0).r,texelFetch(validity,ij,0).r);
}

vec4 mapped()
{
    vec2 uv = 0.5 + 0.5*vec2(position.x,position.y*p.rangeMode.w);
    vec2 xy = clamp(p.region.xy + uv*p.region.zw,vec2(0.0),p.limits.xy);
    if (p.options.x == 0.0) {
        vec2 z = sampleAt(ivec2(floor(xy+0.5)));
        return z.y > 0.0 ? lookupValue(z.x) : p.missing;
    }
    ivec2 a = ivec2(min(floor(xy),p.limits.xy-1.0));
    vec2 t = xy-vec2(a);
    vec2 b0 = mix(sampleAt(a),sampleAt(a+ivec2(1,0)),t.x);
    vec2 b1 = mix(sampleAt(a+ivec2(0,1)),sampleAt(a+ivec2(1,1)),t.x);
    vec2 z = mix(b0,b1,t.y);
    if (z.y <= 0.0 || (p.options.y == 0.0 && z.y < 0.9999999)) return p.missing;
    return lookupValue(p.options.y > 0.0 ? z.x/z.y : z.x);
}

void main()
{
    color = mapped();
    color.a *= p.options.z;
}
