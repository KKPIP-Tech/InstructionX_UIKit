#version 440
// 全屏三角形，坐标从窗口左上角起算。纵轴方向由当前 Qt 后端提供。
layout(location = 0) in vec2 uv;
layout(location = 0) out vec2 position;
layout(std140, binding = 0) uniform Projection {
    vec4 screen;    // 宽、高、纵轴方向、内容不透明度
    vec4 region;    // 回波图左上角和物理尺寸
    vec4 axis;      // 极点、扫描半径、裁剪半径
    vec4 angles;    // 屏幕偏转、首束、末束、方向（全周为零）
    vec4 scan;      // 门数、束数、纹理周期、斜纹宽度
    vec4 base;
    vec4 surround;
    vec4 zero;
    vec4 weak;
    vec4 mediumEcho;
    vec4 strong;
    vec4 peak;
    vec4 missing;
    vec4 blocked;
} params;

void main()
{
    vec2 pt = uv * 2.0 - 1.0;
    gl_Position = vec4(pt.x, -pt.y * params.screen.z, 0.0, 1.0);
    position = uv * params.screen.xy;
}
