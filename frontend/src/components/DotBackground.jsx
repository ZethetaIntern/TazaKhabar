import { useEffect, useRef } from "react";

export default function DotBackground() {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");

    let w = (canvas.width = window.innerWidth);
    let h = (canvas.height = window.innerHeight);

    const COLORS = [
      "#5227FF",
      "#FF3CAC",
      "#00F5D4",
      "#FFD166",
      "#8338EC",
    ];

    const dots = Array.from({ length: 260 }).map(() => ({
      x: Math.random() * w,
      y: Math.random() * h,
      ox: Math.random() * w, // original position
      oy: Math.random() * h,
      vx: 0,
      vy: 0,
      color: COLORS[Math.floor(Math.random() * COLORS.length)],
    }));

    const mouse = { x: null, y: null };

    const onMouseMove = (e) => {
      mouse.x = e.clientX;
      mouse.y = e.clientY;
    };

    window.addEventListener("mousemove", onMouseMove);

    const animate = () => {
      ctx.clearRect(0, 0, w, h);

      dots.forEach((d) => {
        let targetX = d.ox;
        let targetY = d.oy;

        if (mouse.x !== null) {
          const dx = mouse.x - d.x;
          const dy = mouse.y - d.y;
          const dist = Math.sqrt(dx * dx + dy * dy) || 1;

          if (dist < 180) {
            // 🔥 antigravity attraction
            targetX = mouse.x;
            targetY = mouse.y;
          }
        }

        // smooth pull + release
        d.vx += (targetX - d.x) * 0.06;
        d.vy += (targetY - d.y) * 0.06;

        d.x += d.vx;
        d.y += d.vy;

        d.vx *= 0.85;
        d.vy *= 0.85;

        ctx.beginPath();
        ctx.arc(d.x, d.y, 1.4, 0, Math.PI * 2);
        ctx.fillStyle = d.color;
        ctx.globalAlpha = 0.7;
        ctx.fill();
      });

      requestAnimationFrame(animate);
    };

    animate();

    const onResize = () => {
      w = canvas.width = window.innerWidth;
      h = canvas.height = window.innerHeight;
    };

    window.addEventListener("resize", onResize);

    return () => {
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("resize", onResize);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      className="absolute inset-0 z-0 pointer-events-none"
    />
  );
}
