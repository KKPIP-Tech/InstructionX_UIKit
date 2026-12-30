#version 440
layout(location = 0) in vec4 color;
layout(location = 0) out vec4 result;
void main()
{
    if (color.a <= 0.0)
        discard;
    result = vec4(color.rgb * color.a, color.a);
}
