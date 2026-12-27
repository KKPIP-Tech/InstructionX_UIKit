#version 440
// 使用从左上角起算的纹理坐标，屏幕纵轴方向由当前 QRhi 后端提供。
layout(location=0) in vec3 corner;
layout(location=0) out vec2 uv;
void main() {
    uv = corner.xy;
    gl_Position = vec4(uv.x * 2.0 - 1.0, (1.0 - uv.y * 2.0) * corner.z, 0.0, 1.0);
}
