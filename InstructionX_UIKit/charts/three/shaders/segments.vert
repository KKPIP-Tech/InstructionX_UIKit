#version 440
// 相机矩阵含当前后端的裁剪空间校正，比例仅用于屏幕图元。
layout(std140, binding = 0) uniform View {
    mat4 projection;
    vec4 pixel;
    vec4 depth;
} params;
layout(location = 0) in vec2 corner;
layout(location = 1) in vec3 startPt;
layout(location = 2) in vec3 endPt;
layout(location = 3) in vec4 fromColor;
layout(location = 4) in vec4 toColor;
layout(location = 5) in vec2 settings;
layout(location = 0) out vec4 color;
layout(location = 1) out vec4 local;
layout(location = 2) out float pattern;

void main()
{
    vec4 a = params.projection * vec4(startPt, 1.0);
    vec4 b = params.projection * vec4(endPt, 1.0);
    vec2 d = (b.xy/b.w - a.xy/a.w) / params.pixel.xy;
    float len = length(d);
    vec2 dir = len > 0.0001 ? d/len : vec2(1.0,0.0);
    float r = settings.x * 0.5;
    float t = corner.x*0.5 + 0.5;
    vec4 point = mix(a/a.w,b/b.w,t);
    vec2 delta = corner.x*dir + corner.y*vec2(-dir.y,dir.x);
    point.xy += delta * params.pixel.xy * (r + params.pixel.z);
    gl_Position = point;
    local = vec4(t*len + corner.x*(r+params.pixel.z), corner.y*(r+params.pixel.z), len,r);
    pattern = settings.y;
    color = mix(fromColor,toColor,t);
}
