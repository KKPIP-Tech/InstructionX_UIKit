#version 440
layout(location=0) in vec2 coord;
layout(location=1) in vec2 coordB;
layout(location=2) in float positionX;
layout(location=0) out vec4 color;

layout(std140, binding=0) uniform Video {
    vec4 origin;
    vec4 steps;
    vec4 crop;
    vec4 range;
    vec4 convert;
    vec4 backdrop;
    vec4 other;
    vec4 stepsB;
    vec4 cropB;
    vec4 rangeB;
    vec4 convertB;
    vec4 compare;
    vec4 grading;
    vec4 atlas;
    vec4 layer[80];
    vec4 maskTone;
} params;
layout(binding=1) uniform sampler2D imagePlane;
layout(binding=2) uniform sampler2D uvPlane;
layout(binding=3) uniform sampler2D imageB;
layout(binding=4) uniform sampler2D uvB;
layout(binding=5) uniform sampler2D atlasPlane;
layout(binding=6) uniform sampler2D maskPlane;

bool insideFrame(vec2 uv, vec4 rect) {
    return all(greaterThanEqual(uv, rect.xy)) && all(lessThan(uv, rect.zw));
}

vec3 expandYuv(float luma, vec2 uv, vec4 limits, vec4 coeff) {
    float y = (luma - limits.x) * limits.y;
    vec2 cbcr = (uv - limits.z) * limits.w;
    vec3 rgb = vec3(coeff.x * cbcr.y, dot(coeff.yz, cbcr), coeff.w * cbcr.x) + vec3(y);
    return clamp(rgb, 0., 1.);
}

vec4 valueA() {
    vec4 rgba = texture(imagePlane, coord);
    if (params.origin.w < .5) return rgba;
    return vec4(expandYuv(rgba.r, texture(uvPlane, coord).rg, params.range, params.convert), 1.);
}

vec4 valueB() {
    vec4 rgba = texture(imageB, coordB);
    if (params.other.w < .5) return rgba;
    return vec4(expandYuv(rgba.r, texture(uvB, coordB).rg, params.rangeB, params.convertB), 1.);
}

vec3 toLinear(vec3 rgb, float tr) {
    if (tr < .5) return rgb;
    if (tr < 1.5)
        return mix(rgb / 12.92, pow(max(vec3(0.), (rgb+.055)/1.055), vec3(2.4)), step(vec3(.04045), rgb));
    return mix(rgb / 4.5, pow(max(vec3(0.), (rgb+.099)/1.099), vec3(1./.45)), step(vec3(.081), rgb));
}

vec3 displayValue(vec3 v, float mode) {
    if (mode < .5) return v;
    vec3 c = max(vec3(0.), v);
    if (mode < 1.5)
        return mix(c*12.92, 1.055*pow(c, vec3(1./2.4))-.055, step(vec3(.0031308), c));
    return mix(c*4.5, 1.099*pow(c, vec3(.45))-.099, step(vec3(.018), c));
}

vec3 tableLookup(vec3 v, vec4 tableData) {
    float n = tableData.y;
    vec2 size = params.atlas.xy;
    vec3 at = clamp(v, 0., 1.)*(n-1.);
    float y = tableData.x+1.;
    if (tableData.z < 2.) {
        return vec3(texture(atlasPlane, (vec2(at.x,y)+.5)/size).r,
                    texture(atlasPlane, (vec2(at.y,y)+.5)/size).g,
                    texture(atlasPlane, (vec2(at.z,y)+.5)/size).b);
    }
    float columns = floor(size.x/n);
    float z0 = floor(at.z);
    float z1 = min(z0+1., n-1.);
    vec2 a = vec2(mod(z0, columns), floor(z0/columns))*n;
    vec2 b = vec2(mod(z1, columns), floor(z1/columns))*n;
    vec2 base = vec2(.5,y+.5)+at.xy;
    return mix(texture(atlasPlane, (base+a)/size).rgb, texture(atlasPlane, (base+b)/size).rgb, fract(at.z));
}

vec3 graded(vec3 rgb) {
    if (params.grading.w < .5) return rgb;
    vec3 v = toLinear(rgb, params.grading.x);
    if (coord.x >= params.atlas.z) {
        vec3 coeff = vec3(.2126,.7152,.0722);
        for (int i=0; i<16; ++i) {
            if (float(i) >= params.grading.z) break;
            vec3 previous = v;
            vec4 basic = params.layer[i*5];
            v = (v*basic.x-.18)*basic.y+.18;
            float luma = dot(v, coeff);
            v = mix(vec3(luma), v, basic.z);
            float t = clamp(luma, 0., 1.);
            v += params.layer[i*5+1].rgb*(1.-t)*(1.-t) +
                 params.layer[i*5+2].rgb*2.*t*(1.-t) + params.layer[i*5+3].rgb*t*t;
            vec4 curve = params.layer[i*5+4];
            float x = clamp(dot(v, coeff),0.,1.)*(params.atlas.x-1.);
            v += vec3(texture(atlasPlane, (vec2(x,curve.x)+.5)/params.atlas.xy).r);
            if (curve.y >= 2.) v = mix(v, tableLookup(v, curve), curve.w);
            v = mix(previous, v, basic.w);
        }
    }
    return displayValue(v, params.grading.y);
}

void main() {
    bool a = insideFrame(coord, params.crop);
    bool b = insideFrame(coordB, params.cropB);
    color = params.backdrop;
    if (params.compare.y > 1.5) {
        if (a && b) {
            vec4 first = valueA();
            vec4 second = valueB();
            vec3 diff = abs(toLinear(first.rgb, params.compare.z) - toLinear(second.rgb, params.compare.w));
            color = vec4(mix(params.backdrop.rgb, diff, min(first.a, second.a)), 1.);
        }
    } else if (params.compare.y < .5 || positionX < params.compare.x) {
        if (a) {
            vec4 pixel = valueA();
            pixel.rgb = graded(pixel.rgb);
            color = vec4(mix(params.backdrop.rgb, pixel.rgb, pixel.a), 1.);
            if (params.maskTone.a > 0.0) {
                float shade = (1.0-texture(maskPlane, coord).r)*params.maskTone.a;
                color.rgb = mix(color.rgb, params.maskTone.rgb, shade);
            }
        }
    } else if (b) {
        vec4 pixel = valueB();
        color = vec4(mix(params.backdrop.rgb, pixel.rgb, pixel.a), 1.);
    }
}
