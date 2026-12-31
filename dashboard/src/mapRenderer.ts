// Interleaved positions in CSS pixels and RGBA for one draw call.
export type Paint = (dots: Float32Array, size: number, ratio: number) => void;
export function renderer(canvas: HTMLCanvasElement): Paint {
  const gl = canvas.getContext("webgl", { alpha: true, antialias: false });
  if (!gl) {
    const ctx = canvas.getContext("2d")!;
    return (dots, size, ratio) => {
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      for (let i = 0; i < dots.length; i += 6) {
        ctx.fillStyle = `rgba(${dots[i + 2] * 255},${dots[i + 3] * 255},${dots[i + 4] * 255},${dots[i + 5]})`;
        ctx.beginPath();
        ctx.arc(dots[i], dots[i + 1], size / 2, 0, 2 * Math.PI);
        ctx.fill();
      }
    };
  }
  const program = gl.createProgram()!;
  function shader(type: number, source: string) {
    const s = gl!.createShader(type)!;
    gl!.shaderSource(s, source);
    gl!.compileShader(s);
    gl!.attachShader(program, s);
    gl!.deleteShader(s);
  }
  shader(
    gl.VERTEX_SHADER,
    `
    attribute vec2 pos;
    attribute vec4 rgba;
    uniform vec2 frame;
    uniform float size;
    varying lowp vec4 tint;
    void main(){
      gl_Position=vec4((pos/frame*2.-1.)*vec2(1.,-1.),0.,1.);
      gl_PointSize=size;
      tint=rgba;
    }`,
  );
  shader(
    gl.FRAGMENT_SHADER,
    `
    precision mediump float;
    varying lowp vec4 tint;
    void main(){
      float r=length(gl_PointCoord-.5);
      gl_FragColor=vec4(tint.rgb,tint.a*(1.-smoothstep(.32,.50,r)));
    }`,
  );
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS))
    throw new Error("WebGL program failed");
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  for (const [name, count, offset] of [
    ["pos", 2, 0],
    ["rgba", 4, 8],
  ] as const) {
    const loc = gl.getAttribLocation(program, name);
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, count, gl.FLOAT, false, 24, offset);
  }
  gl.enable(gl.BLEND);
  gl.blendFuncSeparate(
    gl.SRC_ALPHA,
    gl.ONE_MINUS_SRC_ALPHA,
    gl.ONE,
    gl.ONE_MINUS_SRC_ALPHA,
  );
  const frame = gl.getUniformLocation(program, "frame"),
    radius = gl.getUniformLocation(program, "size");
  return (dots, size, ratio) => {
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform2f(frame, canvas.width / ratio, canvas.height / ratio);
    gl.uniform1f(radius, size * ratio);
    gl.bufferData(gl.ARRAY_BUFFER, dots, gl.DYNAMIC_DRAW);
    gl.drawArrays(gl.POINTS, 0, dots.length / 6);
  };
}
