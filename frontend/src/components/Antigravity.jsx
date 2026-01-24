import { useEffect, useRef } from 'react';

export default function Antigravity() {
  const canvasRef = useRef(null);
  const particles = useRef([]);
  const mouse = useRef({ x: null, y: null });
  const animationId = useRef(null);
  const time = useRef(0);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    
    // Set canvas size
    const resizeCanvas = () => {
      canvas.width = window.innerWidth;
      canvas.height = window.innerHeight;
    };
    resizeCanvas();
    window.addEventListener('resize', resizeCanvas);

    // Particle class with autonomous behavior
    class Particle {
      constructor(x, y, index) {
        this.x = x;
        this.y = y;
        this.baseX = x;
        this.baseY = y;
        this.size = Math.random() * 3 + 1;
        this.vx = 0;
        this.vy = 0;
        this.index = index;
        
        // Autonomous movement parameters
        this.angle = Math.random() * Math.PI * 2;
        this.orbitRadius = Math.random() * 50 + 20;
        this.orbitSpeed = (Math.random() - 0.5) * 0.02;
        this.flowSpeed = Math.random() * 0.3 + 0.1;
        this.phase = Math.random() * Math.PI * 2;
        
        // Random colors - mix of blues, purples, and warm tones
        const colorChoice = Math.random();
        if (colorChoice < 0.3) {
          this.color = `rgba(59, 130, 246, ${Math.random() * 0.5 + 0.4})`; // Blue
        } else if (colorChoice < 0.6) {
          this.color = `rgba(147, 51, 234, ${Math.random() * 0.5 + 0.4})`; // Purple
        } else {
          this.color = `rgba(251, 146, 60, ${Math.random() * 0.5 + 0.4})`; // Orange
        }
      }

      update(globalTime) {
        // Create flowing wave patterns
        const waveX = Math.sin(globalTime * 0.001 + this.phase) * 30;
        const waveY = Math.cos(globalTime * 0.0015 + this.phase) * 30;
        
        // Circular orbital motion
        this.angle += this.orbitSpeed;
        const orbitX = Math.cos(this.angle) * this.orbitRadius;
        const orbitY = Math.sin(this.angle) * this.orbitRadius;
        
        // Form evolving shapes - figure-8 pattern
        const figureEight = Math.sin(globalTime * 0.0008) * 40;
        const shapeX = Math.sin(globalTime * 0.0012 + this.index * 0.05) * figureEight;
        const shapeY = Math.sin(globalTime * 0.0012 * 2 + this.index * 0.05) * (figureEight * 0.5);
        
        // Calculate target position with all autonomous movements
        const targetX = this.baseX + waveX + orbitX + shapeX;
        const targetY = this.baseY + waveY + orbitY + shapeY;

        // Mouse repulsion (overrides autonomous movement temporarily)
        if (mouse.current.x !== null && mouse.current.y !== null) {
          const dx = this.x - mouse.current.x;
          const dy = this.y - mouse.current.y;
          const distance = Math.sqrt(dx * dx + dy * dy);
          const repulseRadius = 150;

          if (distance < repulseRadius) {
            const force = (repulseRadius - distance) / repulseRadius;
            const angle = Math.atan2(dy, dx);
            this.vx += Math.cos(angle) * force * 3;
            this.vy += Math.sin(angle) * force * 3;
          }
        }

        // Spring back to target position (not just home)
        const homeForce = 0.03;
        this.vx += (targetX - this.x) * homeForce;
        this.vy += (targetY - this.y) * homeForce;

        // Apply friction
        this.vx *= 0.92;
        this.vy *= 0.92;

        // Update position
        this.x += this.vx;
        this.y += this.vy;
        
        // Pulsing size effect
        const pulse = Math.sin(globalTime * 0.002 + this.phase) * 0.5 + 1;
        this.currentSize = this.size * pulse;
      }

      draw() {
        ctx.beginPath();
        ctx.arc(this.x, this.y, this.currentSize, 0, Math.PI * 2);
        ctx.fillStyle = this.color;
        ctx.fill();
        
        // Add glow effect
        ctx.shadowBlur = 10;
        ctx.shadowColor = this.color;
        ctx.fill();
        ctx.shadowBlur = 0;
      }
    }

    // Initialize particles in a grid pattern for better shape formation
    const particleCount = 180;
    particles.current = [];
    
    const cols = Math.ceil(Math.sqrt(particleCount * (canvas.width / canvas.height)));
    const rows = Math.ceil(particleCount / cols);
    const spacingX = canvas.width / (cols + 1);
    const spacingY = canvas.height / (rows + 1);
    
    let index = 0;
    for (let i = 0; i < cols; i++) {
      for (let j = 0; j < rows; j++) {
        if (index >= particleCount) break;
        const x = (i + 1) * spacingX + (Math.random() - 0.5) * 40;
        const y = (j + 1) * spacingY + (Math.random() - 0.5) * 40;
        particles.current.push(new Particle(x, y, index));
        index++;
      }
    }

    // Mouse move handler
    const handleMouseMove = (e) => {
      mouse.current.x = e.clientX;
      mouse.current.y = e.clientY;
    };

    const handleMouseLeave = () => {
      mouse.current.x = null;
      mouse.current.y = null;
    };

    window.addEventListener('mousemove', handleMouseMove);
    window.addEventListener('mouseleave', handleMouseLeave);

    // Animation loop
    const animate = () => {
      time.current += 16; // Approximate ms per frame
      
      ctx.clearRect(0, 0, canvas.width, canvas.height);

      // Draw connections between nearby particles
      particles.current.forEach((particle, i) => {
        particle.update(time.current);
        
        // Draw lines to nearby particles
        for (let j = i + 1; j < particles.current.length; j++) {
          const other = particles.current[j];
          const dx = particle.x - other.x;
          const dy = particle.y - other.y;
          const distance = Math.sqrt(dx * dx + dy * dy);

          if (distance < 100) {
            ctx.beginPath();
            const lineOpacity = (100 - distance) / 100 * 0.25;
            ctx.strokeStyle = `rgba(100, 100, 150, ${lineOpacity})`;
            ctx.lineWidth = 0.5;
            ctx.moveTo(particle.x, particle.y);
            ctx.lineTo(other.x, other.y);
            ctx.stroke();
          }
        }
        
        particle.draw();
      });

      animationId.current = requestAnimationFrame(animate);
    };

    animate();

    // Cleanup
    return () => {
      window.removeEventListener('resize', resizeCanvas);
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseleave', handleMouseLeave);
      if (animationId.current) {
        cancelAnimationFrame(animationId.current);
      }
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      className="absolute inset-0 w-full h-full"
      style={{ background: 'linear-gradient(to bottom, #ffffff, #f8fafc)' }}
    />
  );
}