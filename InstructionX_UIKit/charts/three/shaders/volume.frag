#version 440
// 矩阵已包含目标平台的裁剪空间校正，射线参数始终以物理长度计。
layout(std140,binding = 0) uniform Field {
    mat4 fromNdc;
    mat4 toIndex;
    vec4 dims;
    vec4 low;
    vec4 high;
    vec4 sampling;
    vec4 domain;
    vec4 depth;
    vec4 flags;
    vec4 transfer[256];
} field;
layout(binding = 1) uniform sampler3D rawData;
layout(binding = 2) uniform sampler3D validity;
layout(binding = 3) uniform sampler2D table;
layout(binding = 4) uniform sampler2D sceneDepth;
layout(binding = 5) uniform sampler3D occupancy;
layout(binding = 6) uniform sampler2D sceneColor;
layout(location = 0) in vec2 position;
layout(location = 0) out vec4 result;

vec3 toWorld(float z)
{
    vec4 q = field.fromNdc * vec4(position, z, 1.0);
    return q.xyz / q.w;
}

float absorption(float value)
{
    int a = 0;
    int b = int(field.flags.w)-1;
    for (int j=0; j<8; ++j) {
        if (b <= a+1)
            break;
        int mid = (a+b)/2;
        if (value < field.transfer[mid].x)
            b = mid;
        else
            a = mid;
    }
    vec2 lo = field.transfer[a].xy;
    vec2 hi = field.transfer[b].xy;
    return mix(lo.y, hi.y, clamp((value-lo.x)/(hi.x-lo.x),0.0,1.0));
}

vec4 colorFor(float value)
{
    float low = field.domain.x;
    float high = field.domain.y;
    float t = (value-low)/(high-low);
    if (field.domain.z > 0.5)
        t = log(max(value,low)/low) / log(high/low);
    float x = 1.0 + round(clamp(t,0.0,1.0)*1023.0);
    if (value < low) x = 0.0;
    if (value > high) x = 1025.0;
    if (value <= 0.0 && field.domain.z > 0.5) x = 1026.0;
    return textureLod(table,vec2((x+0.5)/1027.0,0.5),0.0);
}

void main()
{
    vec2 uv = gl_FragCoord.xy/vec2(textureSize(sceneDepth,0));
    vec4 base = field.flags.z > 0.5 ? textureLod(sceneColor,uv,0.0) : vec4(0.0);
    result = base;
    float depth = textureLod(sceneDepth,uv,0.0).r;
    float z = mix(field.depth.z,1.0,depth);
    vec3 front = toWorld(field.depth.x);
    vec3 back = toWorld(field.depth.y);
    vec3 ray = normalize(back-front);
    vec3 d = (field.toIndex * vec4(ray,0.0)).xyz;
    vec3 origin = (field.toIndex * vec4(front,1.0)).xyz;
    vec3 safe = mix(d, vec3(1e-15), lessThan(abs(d),vec3(1e-15)));
    vec3 a = (field.low.xyz-origin)/safe;
    vec3 b = (field.high.xyz-origin)/safe;
    vec3 lower = min(a,b);
    vec3 upper = max(a,b);
    float start = max(max(lower.x,lower.y),max(lower.z,0.0));
    float stop = min(min(upper.x,upper.y),upper.z);
    if (depth < 1.0)
        stop = min(stop,dot(toWorld(z)-front,ray));
    if (stop <= start)
        return;
    float stepSize = field.sampling.x;
    vec4 sum = vec4(0.0);
    bool mip = field.sampling.w > 0.5;
    bool found = false;
    float peak = 0.0;
    int steps = min(int(ceil((stop-start)/stepSize)),int(field.sampling.z));
    for (int i=0; i<steps; ++i) {
        float begin = start+float(i)*stepSize;
        float ds = min(stop-begin, stepSize);
        vec3 p = clamp(origin+d*(begin+0.5*ds),field.low.xyz,field.high.xyz);
        if (field.domain.w > 0.5) {
            vec3 brick = floor(p/field.depth.w);
            if (texelFetch(occupancy,ivec3(brick),0).r < 0.5) {
                vec3 bound = (brick+step(vec3(0.0),safe))*field.depth.w;
                vec3 skip = (bound-p)/safe;
                float jump = min(skip.x,min(skip.y,skip.z));
                i += max(0,int(ceil(jump/stepSize))-1);
                continue;
            }
        }
        if (field.flags.x > 0.5)
            p = floor(p+vec3(0.5));
        vec3 sampleAt = (p+vec3(0.5))/field.dims.xyz;
        if (field.flags.y > 0.5 && textureLod(validity,sampleAt,0.0).r < 0.99999)
            continue;
        float value = textureLod(rawData,sampleAt,0.0).r*field.dims.w;
        if (mip) {
            if (!found || value>peak)
                peak = value;
            found = true;
        } else {
            vec4 color = colorFor(value);
            float alpha = 1.0-exp(-absorption(value)*ds*color.a);
            float weight = (1.0-sum.a)*alpha;
            sum += vec4(color.rgb,1.0)*weight;
            if (sum.a >= field.sampling.y)
                break;
        }
    }
    if (mip && found) {
        sum = colorFor(peak);
        sum.rgb *= sum.a;
    }
    result = sum + (1.0-sum.a)*base;
}
