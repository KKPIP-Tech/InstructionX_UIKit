#version 440
// 位置和大小以逻辑像素提供，绘图边界另外留出一个物理像素的覆盖区。
layout(location = 0) in vec2 corner;
layout(location = 1) in vec4 bounds;
layout(location = 2) in vec4 rgba;
layout(location = 3) in vec2 edge;
layout(location = 4) in vec4 outline;
layout(std140,binding = 0) uniform View {
    vec4 mapping;
    vec4 style;
} p;
layout(location = 0) out vec2 local;
layout(location = 1) out vec4 shape;
layout(location = 2) out vec4 tint;
layout(location = 3) out vec4 border;
layout(location = 4) out float pixel;
void main()
{
    pixel = p.style.z;
    local = corner*(bounds.zw+edge.x*0.5+pixel);
    gl_Position = vec4((bounds.xy+local)*p.mapping.xy+p.mapping.zw,0.0,1.0);
    shape = vec4(bounds.zw,edge.x*0.5,edge.y);
    tint = rgba;
    border = outline;
}
