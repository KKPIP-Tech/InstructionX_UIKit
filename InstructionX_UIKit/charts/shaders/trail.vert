#version 440
// 按路径顺序提交线、箭头和轨迹端点。宽度与头长使用逻辑像素。
layout(location = 0) in vec2 corner;
layout(location = 1) in vec4 centerDelta;
layout(location = 2) in vec4 rgba;
layout(location = 3) in vec2 pen;
layout(std140,binding = 0) uniform View {
    vec4 mapping;
    vec4 style;
} p;
layout(location = 0) out vec2 local;
layout(location = 1) out vec4 shape;
layout(location = 2) out vec4 tint;
void main()
{
    vec2 delta = centerDelta.zw;
    float span = length(delta);
    vec2 tangent = span > 0.0 ? delta/span : vec2(1.0,0.0);
    float radius = pen.x*0.5;
    float head = min(pen.y,span*0.48);
    vec2 bound = vec2(0.5*span+radius,max(radius,head*0.5))+p.style.z;
    local = corner*bound;
    vec2 pos = centerDelta.xy+tangent*local.x+vec2(-tangent.y,tangent.x)*local.y;
    gl_Position = vec4(pos*p.mapping.xy+p.mapping.zw,0.0,1.0);
    shape = vec4(span*0.5,radius,head,p.style.z);
    tint = rgba;
}
