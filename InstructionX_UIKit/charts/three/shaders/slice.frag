#version 440
layout(std140, binding = 1) uniform Field {
    mat4 toIndex;
    vec4 dims;
    vec4 domain;
    vec4 sampling;
} field;
layout(binding = 2) uniform sampler3D rawData;
layout(binding = 3) uniform sampler3D validity;
layout(binding = 4) uniform sampler2D table;
layout(location = 0) in vec3 coord;
layout(location = 0) out vec4 result;
void main()
{
    vec3 p = clamp(coord, vec3(0.0), field.dims.xyz-vec3(1.0));
    if (field.sampling.x > 0.5)
        p = floor(p+vec3(0.5));
    vec3 uv = (p+vec3(0.5))/field.dims.xyz;
    if (field.sampling.y > 0.5 && texture(validity, uv).r < 0.99999)
        discard;
    float value = texture(rawData, uv).r * field.dims.w;
    float low = field.domain.x;
    float high = field.domain.y;
    float t = (value-low)/(high-low);
    if (field.domain.w > 0.5)
        t = log(max(value,low)/low) / log(high/low);
    float x = 1.0 + round(clamp(t,0.0,1.0)*1023.0);
    if (value < low) x = 0.0;
    if (value > high) x = 1025.0;
    if (value <= 0.0 && field.domain.w > 0.5) x = 1026.0;
    vec4 color = texture(table,vec2((x+0.5)/1027.0,0.5));
    if (color.a <= 0.0)
        discard;
    result = vec4(color.rgb*color.a,color.a);
}
