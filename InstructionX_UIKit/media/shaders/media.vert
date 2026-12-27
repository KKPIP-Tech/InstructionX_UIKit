#version 440
layout(location=0) in vec2 point;
layout(location=0) out vec2 coord;
layout(location=1) out vec2 coordB;
layout(location=2) out float positionX;

layout(std140, binding=0) uniform Video {
    vec4 origin;
    vec4 steps;
    vec4 crop;
    vec4 range;
    vec4 convert;
    vec4 backdrop;
    vec4 other;
    vec4 stepsB;
    vec4 cropB;
    vec4 rangeB;
    vec4 convertB;
    vec4 compare;
    vec4 grading;
    vec4 atlas;
    vec4 layer[80];
    vec4 maskTone;
} params;

void main() {
    gl_Position = vec4(2.0 * point.x - 1.0, (1.0 - 2.0 * point.y) * params.origin.z, 0.0, 1.0);
    coord = params.origin.xy + point.x * params.steps.xy + point.y * params.steps.zw;
    coordB = params.other.xy + point.x * params.stepsB.xy + point.y * params.stepsB.zw;
    positionX = point.x;
}
