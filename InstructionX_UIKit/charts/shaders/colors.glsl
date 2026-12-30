// 先在数值空间内插，再按与 Scale.normalize 相同的区间映射到颜色。
layout(std140,binding = 0) uniform Parameters {
    vec4 region;
    vec4 rangeMode;
    vec4 options;
    vec4 missing;
    vec4 under;
    vec4 over;
    vec4 nonPositive;
    vec4 limits;
    vec4 cuts[16];
} p;
layout(binding = 3) uniform sampler2D ramp;

float band(float v)
{
    int end = int(p.options.w);
    int first = 0;
    int last = end;
    for (int step = 0; step < 7; ++step) {
        if (first >= last) break;
        int m = (first+last)/2;
        if (v < p.cuts[m/4][m%4]) last = m;
        else first = m+1;
    }
    return float(first)/float(max(1,end));
}

vec4 lookupValue(float v)
{
    float lo = p.rangeMode.x;
    float hi = p.rangeMode.y;
    bool logarithmic = p.rangeMode.z > 0.5;
    if (logarithmic && v <= 0.0) return p.nonPositive;
    if (v < lo && p.under.a >= 0.0) return p.under;
    if (v > hi && p.over.a >= 0.0) return p.over;
    float f;
    if (p.options.w >= 0.0) f = band(v);
    else if (logarithmic) f = log(max(lo,v)/lo)/log(hi/lo);
    else f = (v-lo)/(hi-lo);
    return texelFetch(ramp,ivec2(int(roundEven(clamp(f,0.0,1.0)*1023.0)),0),0);
}
