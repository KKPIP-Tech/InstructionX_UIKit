#version 440
layout(std140, binding=0) uniform Composite {
    vec4 source;
    vec4 windowing;
    vec4 info;
    vec4 lens;
    vec4 tint;
    vec4 regions[16];
} params;
layout(location=0) in vec2 sceneUV;
layout(location=0) out vec4 fragColor;
layout(binding=1) uniform sampler3D secondary;

vec4 mapped(vec3 pos)
{
    if (any(lessThan(pos, vec3(0.0))) || any(greaterThan(pos, vec3(1.0)))) return vec4(0.0);
    float encoding = params.info.y;
    vec4 raw = textureLod(secondary, pos, 0.0);
    if (encoding == 2.0) return params.windowing.z > 0.5 ? vec4(1.0-raw.rgb, raw.a) : raw;
    if ((encoding == 1.0 || encoding == 4.0) && raw.g < 0.99999) return vec4(0.0);
    float v = raw.r;
    if (encoding < 3.0) {
        v *= 65535.0;
        if (params.windowing.w < 0.5) v = floor(v+0.5);
    }
    v = (v-params.source.y)*params.source.z+params.source.w;
    float g = params.windowing.y > 0.0 ? clamp((v-params.windowing.x)/params.windowing.y+0.5, 0.0, 1.0)
                                    : (v > params.windowing.x ? 1.0 : 0.0);
    if (params.windowing.z > 0.5) g = 1.0-g;
    return vec4(vec3(g), 1.0);
}

void main()
{
    fragColor = vec4(0.0);
    for (int i = 0; i < int(params.info.x); ++i) {
        int k = i*4;
        vec4 r = params.regions[k];
        if (any(lessThan(sceneUV, r.xy)) || any(greaterThanEqual(sceneUV, r.zw))) continue;
        vec2 uv = (sceneUV-r.xy)/(r.zw-r.xy);
        vec4 a = params.regions[k+1];
        vec4 b = params.regions[k+2];
        vec2 dims = vec2(a.w, b.w);
        float mode = params.info.z;
        if (mode == 2.0) {
            vec2 check = floor(uv*dims/params.lens.w);
            if (mod(check.x+check.y, 2.0) > 0.5) return;
        }
        if (mode == 3.0 && length((uv-params.lens.xy)*dims) > params.lens.z) return;
        vec4 color = mapped(a.xyz+uv.x*b.xyz+uv.y*params.regions[k+3].xyz);
        if (mode == 1.0) color.rgb *= params.tint.rgb;
        color.a *= params.info.w;
        fragColor = vec4(color.rgb*color.a, color.a);
        return;
    }
}
