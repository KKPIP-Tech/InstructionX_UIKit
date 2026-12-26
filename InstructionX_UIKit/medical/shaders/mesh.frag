#version 440
layout(location = 0) in vec3 rgb;
layout(location = 0) out vec4 fragColor;

void main()
{
    fragColor = vec4(rgb, 1.0);
}
