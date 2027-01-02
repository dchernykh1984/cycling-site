// What draws the picture, by the name WebGL gives it: the graphics card, or the processor in its stead (issue #864)
export const byProcessor = name => /SwiftShader|Software Renderer|llvmpipe|Basic Render/.test(name);
