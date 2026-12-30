#version 440
// 以逻辑像素给出中心和投影向量。仅包围对应的箭头，留出物理像素的抗锯齿边缘。
layout(location = 0) in vec2 corner;
layout(location = 1) in vec4 centerDelta;
layout(location = 2) in vec4 rgba;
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
    float radius = span > 0.0 ? p.style.x*0.5 : 2.0;
    float head = p.style.y*min(5.0,span*0.48);
    vec2 bound = vec2(0.5*span+radius,max(radius,head*0.5))+p.style.z;
    local = corner*bound;
    vec2 pos = centerDelta.xy+tangent*local.x+vec2(-tangent.y,tangent.x)*local.y;
    gl_Position = vec4(pos*p.mapping.xy+p.mapping.zw,0.0,1.0);
    shape = vec4(span*0.5,radius,head,p.style.z);
    tint = rgba;
}
