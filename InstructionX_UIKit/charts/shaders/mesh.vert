#version 440
// 数值随三角形重心坐标内插。三个顶点携带相同的单元有效性。
layout(location = 0) in vec4 vertex;
layout(location = 0) out vec2 scalar;
void main()
{
    gl_Position = vec4(vertex.xy, 0.0, 1.0);
    scalar = vertex.zw;
}
