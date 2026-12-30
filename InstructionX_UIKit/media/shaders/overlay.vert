#version 440
// 将叠层实际覆盖的物理像素矩形映射到当前后端的裁剪空间。
layout(location=0) in vec2 corner;
layout(location=0) out vec2 uv;
layout(std140, binding=0) uniform Area {
    vec4 rect;
} params;

void main() {
    gl_Position = vec4(params.rect.xy + corner * params.rect.zw, 0., 1.);
    uv = corner;
}
