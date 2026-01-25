import { useEffect, useRef } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

gsap.registerPlugin(ScrollTrigger);

const steps = [
  { title: "Data Collection", tech: "Reddit • YouTube • News APIs" },
  { title: "Data Ingestion", tech: "Supabase" },
  { title: "Embedding", tech: "all-MiniLM-L6-v2" },
  { title: "Topic Discovery", tech: "BERTopic" },
  { title: "Narrative Mapping", tech: "News + Social Graph" },
  { title: "Topic/Label Summarization", tech: "Ollama 3.2" },
  { title: "Dashboard", tech: "Visualization Layer" },
];

function DotGrid({ dotSize = 2, gap = 28 }) {
  return (
    <div
      className="absolute inset-0"
      style={{
        backgroundImage: `radial-gradient(circle, rgba(0,0,0,0.08) ${dotSize}px, transparent ${dotSize}px)`,
        backgroundSize: `${gap}px ${gap}px`,
      }}
    />
  );
}

export default function ArchitectureFlow() {
  const sectionRef = useRef(null);
  const pathRef = useRef(null);
  const nodesRef = useRef([]);
  const titleRef = useRef(null);

  useEffect(() => {
    const pathLength = pathRef.current.getTotalLength();

    // Initial states
    gsap.set(pathRef.current, {
      strokeDasharray: pathLength,
      strokeDashoffset: pathLength,
    });

    gsap.set(titleRef.current, { opacity: 0, y: -20 });

    nodesRef.current.forEach((node) => {
      if (!node) return;
      gsap.set(node.querySelector(".node-dot"), { scale: 0, opacity: 0 });
      gsap.set(node.querySelector(".node-connector"), { scaleY: 0 });
      gsap.set(node.querySelector(".node-card"), { opacity: 0, scale: 0.95 });
    });

    const tl = gsap.timeline({
      scrollTrigger: {
        trigger: sectionRef.current,
        start: "top top",        // ✅ starts ONLY when section hits viewport
        end: "+=300%",           // enough scroll space
        scrub: true,
        pin: true,               // ✅ replaces sticky
        anticipatePin: 1,
      },
    });

    // Title
    tl.to(titleRef.current, {
      opacity: 1,
      y: 0,
      duration: 0.3,
      ease: "power2.out",
    });

    // Path draw
    tl.to(
      pathRef.current,
      {
        strokeDashoffset: 0,
        duration: 3,
        ease: "none",
      },
      0.3
    );

    // Nodes
    nodesRef.current.forEach((node, i) => {
      if (!node) return;

      const dot = node.querySelector(".node-dot");
      const connector = node.querySelector(".node-connector");
      const card = node.querySelector(".node-card");

      const progress = i / (steps.length - 1);
      const t = 0.3 + progress * 3;

      tl.to(dot, { scale: 1, opacity: 1, duration: 0.2 }, t);
      tl.to(connector, { scaleY: 1, duration: 0.15 }, t + 0.1);
      tl.to(card, { opacity: 1, scale: 1, duration: 0.25 }, t + 0.15);
    });

    return () => {
      tl.scrollTrigger?.kill();
      tl.kill();
    };
  }, []);

  return (
    <section ref={sectionRef} className="relative h-screen bg-white overflow-hidden">
      <DotGrid />

      <div className="relative z-10 h-full flex items-center justify-center px-8">
        <div className="w-full max-w-7xl">

          <div ref={titleRef} className="text-center mb-16">
            <h2 className="text-5xl font-bold text-black mb-3">
              System Architecture
            </h2>
            <p className="text-lg text-neutral-600">
              End-to-end pipeline for narrative intelligence
            </p>
          </div>

          <div className="relative">
            <svg viewBox="0 0 1400 280" className="w-full h-[280px]">
              <path
                ref={pathRef}
                d="
                  M 50 140
                  C 200 75, 280 205, 450 140
                  S 650 140, 800 140
                  S 1000 75, 1150 140
                  L 1350 140
                "
                fill="none"
                stroke="#000"
                strokeOpacity="0.35"
                strokeWidth="2.5"
                strokeLinecap="round"
              />
            </svg>

            <div className="absolute inset-0">
              {steps.map((step, i) => {
                const left = (i / (steps.length - 1)) * 100;
                const above = i % 2 === 1;

                return (
                  <div
                    key={i}
                    ref={(el) => (nodesRef.current[i] = el)}
                    className="absolute"
                    style={{
                      left: `${left}%`,
                      top: "50%",
                      transform: "translate(-50%, -50%)",
                    }}
                  >
                    <div className="relative">
                      <div className="node-dot absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-20">
                        <div className="w-3 h-3 rounded-full bg-black" />
                      </div>

                      <div
                        className="absolute left-1/2 -translate-x-1/2 w-52"
                        style={{ [above ? "bottom" : "top"]: "18px" }}
                      >
                        <div
                          className="node-connector absolute left-1/2 -translate-x-1/2 w-px bg-black/20"
                          style={{
                            height: "16px",
                            transformOrigin: above ? "bottom" : "top",
                            [above ? "top" : "bottom"]: "calc(100% - 2px)",
                          }}
                        />

                        <div className="node-card backdrop-blur-md bg-white/80 border border-black/10 rounded-2xl px-5 py-4 shadow-xl">
                          <h3 className="text-sm font-bold text-black text-center mb-1">
                            {step.title}
                          </h3>
                          <p className="text-xs text-neutral-600 text-center font-medium">
                            {step.tech}
                          </p>
                        </div>
                      </div>

                    </div>
                  </div>
                );
              })}
            </div>

          </div>
        </div>
      </div>
    </section>
  );
}
