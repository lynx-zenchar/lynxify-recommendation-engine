import { memo, useEffect, useRef } from "react";
export function Brand() {
  return (
    <div className="brand">
      <svg width="34" height="34" viewBox="0 0 40 40" aria-hidden>
        <path fill="currentColor" d="M2 3 15 11 25 11 38 3 35 24 20 38 5 24Z" />
        <path
          fill="#0c100b"
          d="M7 14 18 19 17 24 11 21ZM33 14 22 19 23 24 29 21ZM16 28H24L20 32Z"
        />
      </svg>
      Lynxify
    </div>
  );
}

export const RecordArt = memo(function RecordArt() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const c = ref.current!,
      ctx = c.getContext("2d")!;
    const pi = Math.PI;
    ctx.scale(2, 2);
    ctx.translate(320, 320);
    ctx.rotate(-0.31);
    for (let i = 0; i < 172; i++) {
      const t = i / 171;
      ctx.beginPath();
      for (let j = 0; j <= 720; j++) {
        const a = (j * pi) / 360,
          env = 0.65 + 0.35 * Math.sin(a * 3 + t * 4);
        const r =
          82 +
          159 * t +
          (34 * Math.sin(a * 3 - 4 * t) +
            20 * Math.cos(a * 5 + 3 * t) +
            8 * Math.sin(11 * a + 2 * t)) *
            Math.sin(pi * t * 0.84) +
          17 * t * Math.cos(2 * a);
        const x = r * Math.cos(a),
          y = r * Math.sin(a) + env * 35 * Math.sin(a * 2 - 6 * t);
        ctx.lineTo(x, y);
      }
      ctx.closePath();
      ctx.strokeStyle =
        "rgba(" +
        Math.round(95 + 96 * t) +
        ",255," +
        Math.round(155 - 80 * t) +
        "," +
        (0.25 + 0.49 * t + 0.18 * Math.sin(7 * t)) +
        ")";
      ctx.lineWidth = 0.75;
      ctx.stroke();
    }
    for (let i = 0; i < 360; i++) {
      ctx.rotate(pi / 180);
      ctx.beginPath();
      ctx.moveTo(0, 292);
      ctx.lineTo(0, i % 30 === 0 ? 304 : i % 5 === 0 ? 298 : 294);
      ctx.strokeStyle = i % 30 === 0 ? "#c0ff91" : "#52614e";
      ctx.stroke();
    }
    ctx.beginPath();
    ctx.arc(0, 0, 51, 0, 2 * pi);
    ctx.strokeStyle = "#45563b";
    ctx.stroke();
    ctx.rotate(0.31);
    [7, 18, 32, 21, 40, 14, 7].forEach((h, i) => {
      ctx.fillStyle = "#b0fe70";
      ctx.fillRect(i * 6 - 20, -h / 2, 4, h);
    });
  }, []);
  return (
    <canvas
      className="record"
      ref={ref}
      width={1280}
      height={1280}
      aria-hidden
    />
  );
});
