#version 440
// 每个实例先填充再描边。同层相交的半透明边框按输入顺序合成。
layout(location = 0) in vec2 local;
layout(location = 1) in vec4 shape;
layout(location = 2) in vec4 tint;
layout(location = 3) in vec4 border;
layout(location = 4) in float pixel;
layout(location = 0) out vec4 color;
void main()
{
    vec2 p = abs(local);
    float sd;
    if (shape.w < 0.0) {
        // 把斜边旋到竖直边的方向，求点到最近边段的带符号距离。
        vec2 n = vec2(0.5,-0.8660254038);
        p -= 2.0*min(dot(p,n),0.0)*n;
        p -= vec2(shape.x,clamp(p.y,-0.5*shape.y,0.5*shape.y));
        sd = length(p)*sign(p.x);
    } else {
        vec2 d = p-shape.xy+shape.w;
        sd = length(max(d,vec2(0.0)))+min(max(d.x,d.y),0.0)-shape.w;
    }
    float alpha = tint.a*clamp(0.5-sd/pixel,0.0,1.0);
    float line = border.a*(clamp(0.5+(shape.z-sd)/pixel,0.0,1.0)
                           -clamp(0.5-(shape.z+sd)/pixel,0.0,1.0));
    color = vec4(border.rgb,1.0)*line+vec4(tint.rgb,1.0)*alpha*(1.0-line);
}
