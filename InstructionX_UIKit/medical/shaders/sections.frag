#version 440
layout(std140, binding = 0) uniform Sections {
    vec4 source;
    vec4 windowing;
    vec4 background;
    vec4 info;
    vec4 regions[48];
    vec4 nodes[128];
} params;
layout(location = 0) in vec2 sceneUV;
layout(location = 0) out vec4 fragColor;
layout(binding = 1) uniform sampler3D voxels;
#ifdef BLOCK_INDEX
layout(binding = 2) uniform sampler3D limits;
#endif
#if defined(BLOCK_INDEX) || defined(SCREEN_SPANS)
layout(std140, binding = 3) uniform Spans {
    vec4 depths[768];
} spans;
#endif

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

vec4 transferColor(float g, int n, float style)
{
    // 短线性曲线用静态索引，避免每个样本都在均匀缓冲区内二分查找。
    if ((n == 5 || n == 6) && style == 0.0) {
        vec3 x = vec3(params.nodes[2].x, params.nodes[4].x, params.nodes[6].x);
        if (g <= x.y) {
            if (g <= x.x) return mix(params.nodes[1], params.nodes[3], g/x.x);
            return mix(params.nodes[3], params.nodes[5], (g-x.x)/(x.y-x.x));
        }
        if (g <= x.z) return mix(params.nodes[5], params.nodes[7], (g-x.y)/(x.z-x.y));
        if (n == 5) return mix(params.nodes[7], params.nodes[9], (g-x.z)/(1.0-x.z));
        float fourth = params.nodes[8].x;
        if (g <= fourth) return mix(params.nodes[7], params.nodes[9], (g-x.z)/(fourth-x.z));
        return mix(params.nodes[9], params.nodes[11], (g-fourth)/(1.0-fourth));
    }
    int first = 0;
    int last = n-1;
    for (int i = 0; i < 6; ++i) {
        if (first+1 >= last) break;
        int mid = (first+last)/2;
        if (params.nodes[mid*2].x <= g) first = mid;
        else last = mid;
    }
    float low = params.nodes[first*2].x;
    float high = params.nodes[last*2].x;
    // 直接比较阶梯节点，避免设备除法把最后一个端点舍入到 1 的下侧。
    if (style == 1.0) return params.nodes[(g >= high ? last : first)*2+1];
    float t = clamp((g-low)/(high-low), 0.0, 1.0);
    if (style == 2.0) t = t*t*(3.0-2.0*t);
    return mix(params.nodes[first*2+1], params.nodes[last*2+1], t);
}

float derivative(vec3 p, vec3 stepVector)
{
    float a, b;
    bool left = readValue(clamp(p+stepVector, 0.0, 1.0), a);
    bool right = readValue(clamp(p-stepVector, 0.0, 1.0), b);
    return left && right ? a-b : 0.0;
}

vec4 traceVolume(int k, vec2 uv)
{
    vec3 origin = params.regions[k+1].xyz;
    vec4 u = params.regions[k+2];
    vec4 v = params.regions[k+3];
    vec4 forward = params.regions[k+4];
    vec3 dir = forward.xyz;
    vec2 xy = uv - 0.5 - params.regions[k+11].yz;
    vec3 delta = xy.x*u.xyz + xy.y*v.xyz;
    if (forward.w > 0.0) {
        vec2 physical = xy * vec2(u.w, v.w) / forward.w;
        dir = (dir + delta/forward.w) * inversesqrt(1.0+dot(physical,physical));
    } else origin += delta;
    vec4 boxMin = params.regions[k+5];
    vec4 boxMax = params.regions[k+6];
    vec4 options = params.regions[k+7];
    vec3 invDir = 1.0 / mix(dir, vec3(1.0e-12), lessThan(abs(dir), vec3(1.0e-12)));
    vec3 a = (boxMin.xyz-origin)*invDir;
    vec3 b = (boxMax.xyz-origin)*invDir;
    vec3 nearP = min(a,b);
    vec3 farP = max(a,b);
    float start = max(0.0, max(nearP.x, max(nearP.y, nearP.z)));
    float end = min(farP.x, min(farP.y, farP.z));
    if (end <= start) return params.background;
    float stepSize = boxMin.w;
    float projection = boxMax.w;
    int count = min(4096, int(ceil((end-start)/stepSize)));
    vec4 result = vec4(0.0);
    bool have = false;
    float best = 0.0;
    float depth = -1.0;
    float transparent = params.regions[k+11].w;
    int nodeCount = int(params.regions[k+11].x);
#ifdef BLOCK_INDEX
    // 步号始终相对原始入射点。整块不可能改变画面时直接前进到下一块，
    // 保留块边界最后的零头，进入有效区后仍在原采样相位上取值。
    float edge = params.info.z;
    vec3 size = vec3(params.regions[k+8].w, params.regions[k+9].w, params.regions[k+10].w);
    vec3 grid = size/max(1.0, edge);
    vec3 invGrid = 1.0/ceil(grid);
    vec3 farSide = step(vec3(0.0), dir);
    int nextCell = 0;
#endif
    int firstStep = 0;
#if defined(BLOCK_INDEX) || defined(SCREEN_SPANS)
    if (params.info.w > 0.0) {
        // 极值投影的窗外灰阶仍可见，先实际采样再缩短范围。擦边未命中时沿用原路径。
        if (projection != 0.0) {
            have = readValue(origin+dir*(start+0.5*min(stepSize, end-start)), best);
        }
        if (projection == 0.0 || have) {
            vec2 tile = clamp(floor(uv*vec2(64.0, 48.0)), vec2(0.0), vec2(63.0, 47.0));
            int slot = int(tile.y)*64+int(tile.x);
            float code = spans.depths[slot/4][slot-(slot/4)*4];
            float exitCode = floor(code/4096.0);
            float startCode = code-4096.0*exitCode;
            if (startCode >= exitCode) return have ? vec4(vec3(grey(best)), 1.0) : params.background;
            float bias = (params.info.w-start)/stepSize-2048.0;
            firstStep = max(0, int(floor(startCode+bias-1.0)));
            count = min(count, int(ceil(exitCode+bias+1.0)));
        }
    }
#endif
    for (int i = firstStep; i < count; ++i) {
        float travel = start + float(i)*stepSize;
        float ds = clamp(end-travel, 0.0, stepSize);
        float distance = travel+0.5*ds;
        vec3 pos = origin+dir*distance;
#ifdef BLOCK_INDEX
        if (i >= nextCell) {
            vec3 cell = clamp(floor(pos*grid), vec3(0.0), ceil(grid)-1.0);
            vec2 bounds = textureLod(limits, (cell+0.5)*invGrid, 0.0).rg*65535.0;
            // 对归一化采样和边界舍入额外外扩一个原始码值。
            bounds += vec2(-1.0, 1.0);
            vec2 values = (bounds-params.source.y)*params.source.z + params.source.w;
            float low = min(values.x, values.y);
            float high = max(values.x, values.y);
            vec3 exitT = ((cell+farSide)/grid-origin)*invDir;
            exitT = mix(exitT, vec3(1.0e20), lessThan(abs(dir),vec3(1.0e-12)));
            float leave = min(end, min(exitT.x, min(exitT.y,exitT.z)));
            nextCell = max(i+1, int(floor((leave-start)/stepSize+0.49)));
            bool skip = false;
            if (projection == 0.0) {
                skip = grey(params.windowing.z > 0.5 ? low : high) <= transparent;
            } else {
                // 射线擦过体边时可能没有任何有效样本，不能把初始比较界当作命中。
                if (!have) {
                    float first;
                    if (!readValue(pos, first)) {
                        nextCell = i+1;
                        continue;
                    }
                    best = first;
                    have = true;
                }
                skip = projection == 1.0 ? high <= max(best, params.windowing.x-0.5*params.windowing.y)
                                         : low >= min(best, params.windowing.x+0.5*params.windowing.y);
            }
            if (skip) {
                if (leave >= end) break;
                i = nextCell-1;
                continue;
            }
        }
#endif
        float value;
        if (!readValue(pos, value)) continue;
        if (projection > 0.0) {
            if (!have || (projection == 1.0 ? value > best : value < best)) best = value;
            have = true;
            if ((projection == 1.0 ? best-params.windowing.x : params.windowing.x-best)
                    >= 0.5*params.windowing.y) break;
        } else {
            float g = grey(value);
            if (g <= transparent) continue;
            vec4 rgba = transferColor(g, nodeCount, options.y);
            float weight = (1.0-result.a)*(1.0-pow(max(0.0, 1.0-rgba.a*options.x), ds/options.w));
            result += vec4(rgba.rgb, 1.0)*weight;
            if (result.a >= 0.1 && depth < 0.0) depth = distance;
            if (result.a >= 0.995) break;
        }
    }
    if (projection > 0.0) return have ? vec4(vec3(grey(best)), 1.0) : params.background;
    if (options.z > 0.0 && depth >= 0.0) {
        vec3 p = origin+dir*depth;
        vec3 grad = vec3(derivative(p, params.regions[k+8].xyz),
                         derivative(p, params.regions[k+9].xyz),
                         derivative(p, params.regions[k+10].xyz));
        float factor = length(grad) > 0.00001 ?
            0.42+0.68*abs(dot(normalize(grad), vec3(-0.34,-0.47,-0.81))) : 0.93;
        result.rgb *= factor;
    }
    return vec4(result.rgb + (1.0-result.a)*params.background.rgb, 1.0);
}

void main()
{
    fragColor = params.background;
    for (int i = 0; i < int(params.info.x); ++i) {
        int k = i * 12;
        vec4 r = params.regions[k];
        if (all(greaterThanEqual(sceneUV, r.xy)) && all(lessThan(sceneUV, r.zw))) {
            vec2 uv = (sceneUV - r.xy) / (r.zw - r.xy);
            if (params.regions[k+1].w == 4.0) fragColor = traceVolume(k, uv);
            else fragColor = slab(k, uv);
            return;
        }
    }
}
