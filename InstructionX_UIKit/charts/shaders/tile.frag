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
    if (shape.w < -2.5) {
        // 水平或垂直线的圆端覆盖。半长取零的分量与线段垂直。
        sd = length(max(p-shape.xy,vec2(0.0)));
        float a = border.a*clamp(0.5+(shape.z-sd)/pixel,0.0,1.0);
        color = vec4(border.rgb,1.0)*a;
        return;
    } else if (shape.w < -1.5) {
        // 状态斜纹。两个端点已在源区间裁剪后算好，外侧保留半个像素的圆头。
        float t = clamp(0.5*(local.x-local.y),-shape.x,shape.x);
        sd = length(local-vec2(t,-t))-0.5;
    } else if (shape.w < 0.0) {
        // 把斜边旋到竖直边的方向，求点到最近边段的带符号距离。
        vec2 n = vec2(0.5,-0.8660254038);
        p -= 2.0*min(dot(p,n),0.0)*n;
        p -= vec2(shape.x,clamp(p.y,-0.5*shape.y,0.5*shape.y));
        sd = length(p)*sign(p.x);
    } else {
        vec2 radii = min(shape.xy,vec2(shape.w));
        vec2 d = p-shape.xy+radii;
        if (radii.x!=radii.y && min(d.x,d.y)>0.0) {
            vec2 u = d/radii;
            float z = length(u);
            sd = (z-1.0)*z/length(u/radii);
        } else if (radii.x==radii.y) {
            sd = length(max(d,vec2(0.0)))+min(max(d.x,d.y),0.0)-radii.x;
        } else {
            sd = max(p.x-shape.x,p.y-shape.y);
        }
    }
    float alpha = tint.a*clamp(0.5-sd/pixel,0.0,1.0);
    float line = border.a*(clamp(0.5+(shape.z-sd)/pixel,0.0,1.0)
                           -clamp(0.5-(shape.z+sd)/pixel,0.0,1.0));
    color = vec4(border.rgb,1.0)*line+vec4(tint.rgb,1.0)*alpha*(1.0-line);
}
