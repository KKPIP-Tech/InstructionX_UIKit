#version 440
layout(std140, binding=0) uniform Segments {
    vec4 source;
    vec4 flags;
    vec4 extent;
    vec4 projection[3];
    vec4 regions[48];
    vec4 palette[128];
} params;
layout(location=0) in vec2 sceneUV;
layout(location=0) out vec4 fragColor;
layout(binding=1) uniform sampler3D labels;

float codeAt(vec3 xyz)
{
    if (any(lessThan(xyz, vec3(0.0))) || any(greaterThanEqual(xyz, vec3(1.0)))) return -1.0;
    return floor(textureLod(labels, xyz, 0.0).r*params.flags.x+0.5);
}

int locate(float code)
{
    if (code < 0.0) return -1;
    if (params.flags.z > 0.0) return code > 0.0 ? 0 : -1;
    int count = int(params.source.z);
    int a = 0;
    int b = count;
    for (int step = 0; step < 8; ++step) {
        if (a >= b) break;
        int k = (a+b)/2;
        if (params.palette[k].x < code) a = k+1;
        else b = k;
    }
    if (a >= count) return -1;
    return params.palette[a].x == code ? a : -1;
}

float codeFor(int k, vec2 uv)
{
    vec4 origin = params.regions[k+1];
    vec4 u = params.regions[k+2];
    vec4 v = params.regions[k+3];
    if (origin.w != 4.0) return codeAt(origin.xyz + uv.x*u.xyz + uv.y*v.xyz);
    vec4 aim = params.regions[k+4];
    vec3 dir = aim.xyz;
    vec2 xy = uv - 0.5 - params.regions[k+11].yz;
    vec3 delta = xy.x*u.xyz+xy.y*v.xyz;
    vec3 eye = origin.xyz;
    if (aim.w > 0.0) {
        vec2 physical = xy*vec2(u.w, v.w)/aim.w;
        dir = (dir+delta/aim.w)*inversesqrt(1.0+dot(physical, physical));
    } else eye += delta;
    vec4 low = params.regions[k+5];
    vec3 invDir = 1.0/mix(dir,vec3(1.0e-12),lessThan(abs(dir),vec3(1.0e-12)));
    vec3 a = (low.xyz-eye)*invDir;
    vec3 b = (params.regions[k+6].xyz-eye)*invDir;
    vec3 nearP = min(a,b);
    vec3 farP = max(a,b);
    float start = max(0.0, max(nearP.x,max(nearP.y,nearP.z)));
    float end = min(farP.x,min(farP.y,farP.z));
    if (end <= start) return -1.0;
    int count = min(4096, int(ceil((end-start)/low.w)));
    for (int i = 0; i < count; ++i) {
        float t = start+float(i)*low.w;
        float travel = t+0.5*clamp(end-t, 0.0, low.w);
        vec4 p = vec4(eye+travel*dir,1.0);
        vec3 pos = vec3(dot(params.projection[0],p), dot(params.projection[1],p), dot(params.projection[2],p));
        float code = codeAt(pos);
        if (code <= 0.0 && params.palette[0].x != 0.0) continue;
        if (locate(code) >= 0) return code;
    }
    return -1.0;
}

bool outside(int k, vec2 uv, float code)
{
    float other = codeFor(k, uv);
    return params.flags.z > 0.0 ? other <= 0.0 : other != code;
}

void main()
{
    fragColor = vec4(0.0);
    for (int i=0; i<int(params.source.y); ++i) {
        int k = i*12;
        vec4 r = params.regions[k];
        if (any(lessThan(sceneUV,r.xy)) || any(greaterThanEqual(sceneUV,r.zw))) continue;
        vec2 uv = (sceneUV-r.xy)/(r.zw-r.xy);
        float code = codeFor(k,uv);
        int m = locate(code);
        if (m < 0) return;
        float alpha = params.flags.y == 1.0 ? 0.0 : params.source.w;
        if (params.flags.y > 0.0) {
            vec2 d = vec2(params.flags.w)/((r.zw-r.xy)*params.extent.xy);
            if (outside(k,uv+vec2(d.x,0),code) || outside(k,uv-vec2(d.x,0),code)
                || outside(k,uv+vec2(0,d.y),code) || outside(k,uv-vec2(0,d.y),code)) alpha = 1.0;
        }
        if (params.flags.z > 0.0) alpha *= code/params.flags.z;
        fragColor = vec4(params.palette[m].yzw*alpha,alpha);
        return;
    }
}
