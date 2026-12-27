#version 440
// 保留画笔输出的预乘透明度，颜色不经过原片的范围和调色变换。
layout(location=0) in vec2 uv;
layout(location=0) out vec4 result;
layout(binding=1) uniform sampler2D layer;

void main() {
    result = texture(layer, uv);
}
