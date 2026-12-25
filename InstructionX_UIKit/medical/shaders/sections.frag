#version 440
layout(std140, binding = 0) uniform Sections {
    vec4 source;
    vec4 windowing;
    vec4 background;
    vec4 info;
    vec4 regions[48];
} params;
layout(location = 0) in vec2 sceneUV;
layout(location = 0) out vec4 fragColor;
layout(binding = 1) uniform sampler3D voxels;

bool readValue(vec3 p, out float value)
{
    if (any(lessThan(p, vec3(0.0))) || any(greaterThan(p, vec3(1.0)))) return false;
    vec4 raw = textureLod(voxels, p, 0.0);
    if (params.info.y == 4.0 && raw.g < 0.99999) return false;
    float v = raw.r;
    if (params.info.y < 3.0) {
        v *= 65535.0;
        if (params.windowing.w < 0.5) v = floor(v + 0.5);
    }
    value = (v - params.source.y) * params.source.z + params.source.w;
    return true;
}

float grey(float value)
{
    float g = clamp((value - params.windowing.x)/params.windowing.y + 0.5, 0.0, 1.0);
    return params.windowing.z > 0.5 ? 1.0-g : g;
}

vec4 slab(int k, vec2 uv)
{
    vec4 origin = params.regions[k+1];
    vec3 pos = origin.xyz + uv.x * params.regions[k+2].xyz + uv.y * params.regions[k+3].xyz;
    vec4 delta = params.regions[k+4];
    int count = int(delta.w);
    float valid = 0.0;
    float result = 0.0;
    for (int i = 0; i < count; ++i) {
        float value;
        vec3 p = pos + (float(i) - (delta.w-1.0)*0.5) * delta.xyz;
        if (!readValue(p, value)) continue;
        if (valid == 0.0) result = value;
        else if (origin.w == 1.0) result = max(result, value);
        else if (origin.w == 2.0) result = min(result, value);
        else result += value;
        valid += 1.0;
    }
    if (valid == 0.0) return params.background;
    if (origin.w == 3.0) result /= valid;
    return vec4(vec3(grey(result)), 1.0);
}

void main()
{
    fragColor = params.background;
    for (int i = 0; i < int(params.info.x); ++i) {
        int k = i * 12;
        vec4 r = params.regions[k];
        if (all(greaterThanEqual(sceneUV, r.xy)) && all(lessThan(sceneUV, r.zw))) {
            vec2 uv = (sceneUV - r.xy) / (r.zw - r.xy);
            fragColor = slab(k, uv);
            return;
        }
    }
}
