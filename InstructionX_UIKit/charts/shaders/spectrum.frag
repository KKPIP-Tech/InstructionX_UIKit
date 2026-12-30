#version 440
#extension GL_GOOGLE_include_directive : enable
#include "colors.glsl"

// 第一维是时间，物理精度的索引表由双精度轴边界生成。缺测不参与峰值。
layout(binding = 1) uniform sampler2D rawData;
layout(binding = 2) uniform sampler2D validity;
layout(binding = 4) uniform sampler2D spans;
layout(location = 0) in vec2 position;
layout(location = 0) out vec4 color;

void main()
{
    vec2 uv = 0.5 + 0.5*vec2(position.x,position.y*p.rangeMode.w);
    ivec2 xy = ivec2(floor(uv*p.region.xy));
    int start = int(texelFetch(spans,ivec2(xy.x,0),0).r);
    int stop = int(texelFetch(spans,ivec2(xy.x,1),0).r);
    int low = int(texelFetch(spans,ivec2(xy.y,2),0).r);
    int high = int(texelFetch(spans,ivec2(xy.y,3),0).r);
    int offset = int(p.region.z);
    int count = int(p.region.w);
    bool valid = false;
    float peak = 0.0;
    for (int t = start; t < stop; ++t) {
        int row = t+offset;
        if (row >= count) row -= count;
        for (int i = low; i < high; ++i) {
            ivec2 cell = ivec2(i,row);
            if (texelFetch(validity,cell,0).r > 0.0) {
                float v = texelFetch(rawData,cell,0).r;
                peak = valid ? max(v,peak) : v;
                valid = true;
            }
        }
    }
    color = valid ? lookupValue(peak) : p.missing;
    color.a *= p.options.z;
}
