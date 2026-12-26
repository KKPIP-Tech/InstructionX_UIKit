#version 440
layout(location=0) in vec2 position;
layout(location=0) out vec4 tint;
layout(std140, binding=0) uniform Grid { vec4 color; } grid;
void main()
{
    gl_Position = vec4(position, 0.0, 1.0);
    tint = grid.color;
}
