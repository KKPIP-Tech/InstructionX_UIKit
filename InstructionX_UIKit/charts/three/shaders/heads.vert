#version 440
// 六棱锥的两个底面顶点与一个尖端构成一面。相机矩阵包含平台裁剪空间修正。
layout(std140, binding = 0) uniform View {
    mat4 projection;
    vec4 pixel;
    vec4 depth;
} params;
layout(location = 0) in vec3 corner;
layout(location = 1) in vec3 tip;
layout(location = 2) in vec3 axis;
layout(location = 3) in vec3 leftAxis;
layout(location = 4) in vec3 upAxis;
layout(location = 5) in vec4 rgba;
layout(location = 0) out vec4 color;
void main()
{
    vec3 position = (tip - axis * corner.z) + (leftAxis * corner.x + upAxis * corner.y);
    color = rgba;
    gl_Position = params.projection * vec4(position, 1.0);
}
