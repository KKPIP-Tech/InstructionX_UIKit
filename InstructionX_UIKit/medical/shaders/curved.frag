#version 440
layout(std140, binding = 0) uniform Curved {
    vec4 source;
    vec4 windowing;
    vec4 background;
    vec4 info;
    vec4 strip;
    vec4 down;
    vec4 transform[3];
    vec4 regions[85];
    vec4 points[256];
    vec4 normals[256];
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

vec4 unfold(vec2 uv)
{
    int low = 0;
    int high = int(params.info.z) - 1;
    for (int k=0; k<8; ++k) {
        if (high-low <= 1) break;
        int mid = (low+high)/2;
        if (params.points[mid].w > uv.x) high = mid;
        else low = mid;
    }
    vec4 left = params.points[low];
    vec4 right = params.points[high];
    float f = clamp((uv.x-left.w)/(right.w-left.w), 0.0, 1.0);
    vec3 pos = mix(left.xyz, right.xyz, f) + params.down.xyz*(uv.y-0.5);
    vec3 side = normalize(mix(params.normals[low].xyz, params.normals[high].xyz, f));
    vec3 stepVector = mat3(params.transform[0].xyz, params.transform[1].xyz,
                           params.transform[2].xyz)*side;
    float count = 0.0;
    float result = 0.0;
    for (int i=0; i<int(params.info.w); ++i) {
        float value;
        if (!readValue(pos + (float(i)-(params.info.w-1.0)*0.5)*stepVector, value)) continue;
        if (count == 0.0) result = value;
        else if (params.down.w == 1.0) result = max(result, value);
        else if (params.down.w == 2.0) result = min(result, value);
        else result += value;
        count += 1.0;
    }
    if (count == 0.0) return params.background;
    if (params.down.w == 3.0) result /= count;
    return vec4(vec3(grey(result)), 1.0);
}

bool inside(vec4 r)
{
    return all(greaterThanEqual(sceneUV, r.xy)) && all(lessThan(sceneUV, r.zw));
}

void main()
{
    vec4 box = params.strip;
    if (inside(box)) {
        fragColor = unfold((sceneUV-box.xy)/(box.zw-box.xy));
        return;
    }
    for (int i=0; i<int(params.info.x); ++i) {
        int k = 5*i;
        box = params.regions[k];
        if (!inside(box)) continue;
        vec2 uv = (sceneUV-box.xy)/(box.zw-box.xy);
        vec3 p = params.regions[k+1].xyz + uv.x*params.regions[k+2].xyz + uv.y*params.regions[k+3].xyz;
        float value;
        fragColor = readValue(p, value) ? vec4(vec3(grey(value)), 1.0) : params.background;
        return;
    }
    fragColor = params.background;
}
