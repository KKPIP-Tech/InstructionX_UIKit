#version 440
layout(location = 0) in vec2 corner;
layout(location = 0) out vec2 position;
void main()
{
    gl_Position = vec4(corner, 0.0, 1.0);
    position = corner;
}
