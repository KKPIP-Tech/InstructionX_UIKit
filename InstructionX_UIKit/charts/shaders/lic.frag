#version 440
#extension GL_GOOGLE_include_directive : enable
#include "colors.glsl"

// 与双精度参考卷积一样，沿速度场正反两个方向逐步采噪声。失效格和越界均终止积分。
layout(binding = 1) uniform sampler2D samples;
layout(binding = 2) uniform sampler2D validity;
layout(location = 0) in vec2 position;
layout(location = 0) out vec4 color;

bool accumulate(ivec2 ij,float w,inout vec3 value)
{
    if (w <= 1.e-12) return true;
    if (texelFetch(validity,ij,0).r <= 0.0) return false;
    value += w*texelFetch(samples,ij,0).xyw;
    return true;
}

bool readField(vec2 xy,out vec3 value)
{
    if (any(lessThan(xy,vec2(0.0))) || any(greaterThan(xy,p.limits.xy))) return false;
    ivec2 a = ivec2(min(floor(xy),p.limits.xy-1.0));
    vec2 f = xy-vec2(a);
    value = vec3(0.0);
    if (!accumulate(a,(1.0-f.x)*(1.0-f.y),value)) return false;
    if (!accumulate(a+ivec2(1,0),f.x*(1.0-f.y),value)) return false;
    if (!accumulate(a+ivec2(0,1),(1.0-f.x)*f.y,value)) return false;
    return accumulate(a+ivec2(1,1),f.x*f.y,value);
}

void main()
{
    vec2 uv = 0.5 + 0.5*vec2(position.x,-position.y*p.rangeMode.w);
    ivec2 ij = ivec2(floor(uv*(p.limits.xy+1.0)));
    if (texelFetch(validity,ij,0).r <= 0.0) {
        color = p.missing;
        color.rgb = floor(min(color.rgb*0.86,vec3(1.0))*255.0)/255.0;
        color.a *= p.options.z;
        return;
    }
    vec4 local = texelFetch(samples,ij,0);
    float total = local.w;
    float weight = 1.0;
    int radius = int(p.region.x);
    for (int dir=-1; dir<=1; dir+=2) {
        vec2 point = vec2(ij);
        vec3 field = local.xyw;
        for (int k=1; k<=radius; ++k) {
            float speed = length(field.xy);
            if (speed <= 1.e-14) break;
            point += (float(dir)*p.region.y/speed)*field.xy;
            if (!readField(point,field)) break;
            float w = p.region.z == 0.0 ? 1.0 : 0.5+0.5*cos(float(k)*3.14159265359/float(radius+1));
            total += w*field.z;
            weight += w;
        }
    }
    color = lookupValue(local.z);
    color.a *= p.options.z;
    float light = clamp(0.86+p.region.w*(total/weight-0.5),0.18,1.45);
    color.rgb = floor(min(color.rgb*light,vec3(1.0))*255.0)/255.0;
}
