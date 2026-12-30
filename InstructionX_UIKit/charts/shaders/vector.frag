#version 440
// 圆端线段与三角箭头逐像素覆盖，两者相交处按同一顺序合成。
layout(location = 0) in vec2 local;
layout(location = 1) in vec4 shape;
layout(location = 2) in vec4 tint;
layout(location = 0) out vec4 color;
void main()
{
    float endX = shape.x-shape.z;
    vec2 d = vec2(local.x-clamp(local.x,-shape.x,endX),local.y);
    float shaft = length(d)-shape.y;
    float alpha = tint.a*clamp(0.5-shaft/shape.w,0.0,1.0);
    if (shape.z<0.0) {
        // 尾迹圆点的轮廓。负数以相反数表示内半径。
        alpha *= clamp(0.5+(length(local)+shape.z)/shape.w,0.0,1.0);
    }
    if (shape.z>0.0) {
        float sloping = (local.x-shape.x+2.0*abs(local.y))*inversesqrt(5.0);
        float edge = max(endX-local.x,sloping);
        float head = tint.a*clamp(0.5-edge/shape.w,0.0,1.0);
        alpha = head+(1.0-head)*alpha;
    }
    color = vec4(tint.rgb*alpha,alpha);
}
