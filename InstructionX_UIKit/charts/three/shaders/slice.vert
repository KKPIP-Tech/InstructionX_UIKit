#version 440
layout(std140, binding = 0) uniform View {
    mat4 projection;
    vec4 pixel;
    vec4 depth;
} camera;
layout(std140, binding = 1) uniform Field {
    mat4 toIndex;
    vec4 dims;
    vec4 domain;
    vec4 sampling;
} field;
layout(location = 0) in vec3 position;
layout(location = 1) in vec4 rgba;
layout(location = 0) out vec3 coord;
void main()
{
    coord = (field.toIndex * vec4(position, 1.0)).xyz;
    gl_Position = camera.projection * vec4(position, 1.0);
}
