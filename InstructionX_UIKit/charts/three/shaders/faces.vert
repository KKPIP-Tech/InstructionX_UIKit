#version 440
// 相机矩阵含当前后端的裁剪空间校正，比例仅用于屏幕图元。
layout(std140, binding = 0) uniform View {
    mat4 projection;
    vec4 pixel;
    vec4 depth;
} params;
layout(location = 0) in vec3 position;
layout(location = 1) in vec4 rgba;
layout(location = 0) out vec4 color;
void main()
{
    color = rgba;
    gl_Position = params.projection * vec4(position, 1.0);
}
