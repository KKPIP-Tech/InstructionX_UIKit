#version 440
// 同一实例描述一段带面或一根圆端边线。x 只用原始配对下标，不重新分箱。
layout(location=0) in vec2 corner;
layout(location=1) in vec4 endpoints;
layout(location=2) in vec4 rgba;
layout(location=3) in vec2 bottomPair;
layout(location=4) in float width;
layout(std140,binding=0) uniform View {
    vec4 mapping;
    vec4 style;
} p;
layout(location=0) out vec2 q;
layout(location=1) out vec4 shape;
layout(location=2) out vec4 tint;
void main()
{
    vec2 a = endpoints.xy, b = endpoints.zw;
    float px = p.style.z;
    vec2 pos;
    if (width==0.0) {
        float t = corner.x*0.5+0.5;
        float top = mix(a.y,b.y,t);
        float bottom = mix(bottomPair.x,bottomPair.y,t);
        pos = vec2(mix(a.x,b.x,t),corner.y<0.0?top-px:bottom+px);
        q = vec2(pos.y-top,bottom-pos.y);
        shape = vec4(0.0,0.0,0.0,px);
    } else {
        vec2 delta = b-a;
        float span = length(delta);
        vec2 tangent = span>0.0?delta/span:vec2(1.0,0.0);
        q = corner*(vec2(span*0.5,0.0)+width*0.5+px);
        pos = (a+b)*0.5+tangent*q.x+vec2(-tangent.y,tangent.x)*q.y;
        shape = vec4(span*0.5,width*0.5,1.0,px);
    }
    tint = rgba;
    gl_Position = vec4(pos*p.mapping.xy+p.mapping.zw,0.0,1.0);
}
