#version 440
#extension GL_GOOGLE_include_directive : enable
#include "colors.glsl"
layout(location = 0) in vec2 scalar;
layout(location = 0) out vec4 color;
void main()
{
    if (scalar.y < 0.5) color = p.missing;
    else {
        color = lookupValue(scalar.x);
        color.a *= p.options.z;
    }
}
