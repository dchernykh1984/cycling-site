// What draws the picture, by the name WebGL gives it: the graphics card, or the processor in its stead (issue #864)
export const byProcessor = name => /SwiftShader|Software Renderer|llvmpipe|Basic Render/.test(name);
// the card's own name out of what the engine says round it: its maker, what it draws through, the driver's version
export const cardName = name => name.replace(/^ANGLE \([^,]*, (?:ANGLE Metal Renderer: )?(.*?)(?: \(0x\w+\))?(?: Direct3D.*)?, [^,]*\)$/, '$1');
