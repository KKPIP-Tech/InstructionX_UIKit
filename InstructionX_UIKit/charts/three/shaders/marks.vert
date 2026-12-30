#version 440
// 相机矩阵含当前后端的裁剪空间校正，比例仅用于屏幕图元。
layout(std140, binding = 0) uniform View {
    mat4 projection;
    vec4 pixel;
    vec4 depth;
} params;
layout(location = 0) in vec2 corner;
layout(location = 1) in vec3 position;
layout(location = 2) in vec4 rgba;
layout(location = 3) in vec2 settings;
layout(location = 0) out vec4 color;
layout(location = 1) out vec2 local;
layout(location = 2) out vec2 sizeMode;

void main()
{
    vec4 a = params.projection * vec4(position, 1.0);
    float r = settings.x * 0.5;
    a.xy += corner * (r + params.pixel.z) * params.pixel.xy * a.w;
    gl_Position = a;
    local = corner * (r + params.pixel.z);
    color = rgba;
    sizeMode = vec2(r, settings.y);
}
