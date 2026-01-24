import { useState } from "react";
import { motion, useScroll, useTransform } from "motion/react";
import GradualBlur from "./GradualBlur";
import HorizontalNewsCarousel from "./HorizontalNewsCarousel";
import Particles from "./Particles";
import NewsDashboardWindow from "./NewsDashboardWindow";


export default function Hero() {
  const [isDarkMode, setIsDarkMode] = useState(false);

  const { scrollYProgress } = useScroll({
    offset: ["start start", "end start"]
  });

  /* LOGO */
  const logoScale = useTransform(scrollYProgress, [0, 0.25], [1.4, 1]);
  const logoY = useTransform(scrollYProgress, [0, 0.25], ["0vh", "-10vh"]);

  /* NAVBAR */
  const navOpacity = useTransform(scrollYProgress, [0.1, 0.2], [0, 1]);
  const blur = useTransform(scrollYProgress, [0.1, 0.2], [0, 18]);
  const bgOpacity = useTransform(scrollYProgress, [0.1, 0.2], [0, 0.55]);

  const backdrop = useTransform(blur, v => `blur(${v}px)`);
  const bg = useTransform(bgOpacity, v => `rgba(255,255,255,${v})`);

  const toggleTheme = () => {
    setIsDarkMode(v => !v);
    document.documentElement.classList.toggle("dark");
  };

  return (
    <section className="relative min-h-[240vh] w-full bg-white overflow-hidden">

      {/* 🌌 BACKGROUND LAYER */}
      <div className="absolute inset-0 z-0 pointer-events-none">
        <Particles
          particleColors={["#000000"]}
          particleCount={900}
          particleSpread={10}
          speed={0.1}
          particleBaseSize={100}
          moveParticlesOnHover
          alphaParticles={false}
          disableRotation={false}
          pixelRatio={1}
          className="w-full h-full"
        />

        {/* ✅ Gradual Blur */}
        <GradualBlur
          target="parent"
          position="bottom"
          height="16rem"
          strength={3}
          divCount={7}
          curve="bezier"
          exponential
          opacity={1}
        />
      </div>

      {/* 🧊 NAVBAR */}
      <motion.div
        style={{
          opacity: navOpacity,
          backdropFilter: backdrop,
          WebkitBackdropFilter: backdrop,
          backgroundColor: bg
        }}
        className="
          fixed top-4 left-1/2 -translate-x-1/2 z-40
          w-[95%] max-w-6xl h-16
          rounded-full border border-black/10
          shadow-[0_8px_32px_rgba(0,0,0,0.12)]
        "
      >
        <div className="grid grid-cols-3 items-center h-full px-8">
          {/* LEFT */}
          <nav className="flex gap-6">
            {["Home", "About", "News"].map(item => (
              <a
                key={item}
                href={`#${item.toLowerCase()}`}
                className="text-sm font-medium text-black/70 hover:text-black"
              >
                {item}
              </a>
            ))}
          </nav>

          {/* CENTER */}
          <div className="flex justify-center">
            <span className="text-xl font-bold text-black">
              TaazaKhabar
            </span>
          </div>

          {/* RIGHT */}
          <div className="flex justify-end">
            <button
              onClick={toggleTheme}
              className={`relative w-14 h-7 rounded-full flex items-center px-1
                ${isDarkMode ? "bg-blue-500" : "bg-black/10"}`}
            >
              <motion.div
                className="w-5 h-5 rounded-full bg-white shadow"
                animate={{ x: isDarkMode ? 24 : 0 }}
                transition={{ type: "spring", stiffness: 500, damping: 30 }}
              />
            </button>
          </div>
        </div>
      </motion.div>

      {/* 🔤 HERO LOGO */}
      <motion.div
        style={{ y: logoY, scale: logoScale }}
        className="relative z-20 h-screen flex flex-col items-center justify-center"
      >
        <span className="text-6xl md:text-7xl font-bold text-black">
          TaazaKhabar
        </span>
        <p className="mt-4 text-black/60">
          Signal over noise. Context over chaos.
        </p>
      </motion.div>

      {/* 📰 NEWS CAROUSELS */}
      <div className="relative z-20 -mt-40 space-y-10">
        <HorizontalNewsCarousel direction="rtl" speed={90} />
        <HorizontalNewsCarousel direction="ltr" speed={90} />
      </div>

{/* 🧠 NEWS DASHBOARD */}
<NewsDashboardWindow />

      
    </section>
    
    
  );
}
