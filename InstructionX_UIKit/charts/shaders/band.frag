#version 440
// 填充条带的内部共边为半开边界，避免相邻段重复叠色。两侧线保留圆端。
layout(location=0) in vec2 q;
layout(location=1) in vec4 shape;
layout(location=2) in vec4 tint;
layout(location=0) out vec4 color;
void main()
{
    float a;
    if (shape.z==0.0) {
        vec2 coverage = clamp(q/shape.w+0.5,0.0,1.0);
        a = tint.a*max(0.0,coverage.x+coverage.y-1.0);
    } else {
        vec2 v = vec2(q.x-clamp(q.x,-shape.x,shape.x),q.y);
        a = tint.a*clamp(0.5+(shape.y-length(v))/shape.w,0.0,1.0);
    }
    color = vec4(tint.rgb*a,a);
}
