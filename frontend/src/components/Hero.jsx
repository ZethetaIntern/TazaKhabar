import { motion, useScroll, useTransform } from "motion/react";
import { useNavigate, useLocation } from "react-router-dom";

import GradualBlur from "./GradualBlur";
import HorizontalNewsCarousel from "./HorizontalNewsCarousel";
import Particles from "./Particles";
import NewsDashboardWindow from "./NewsDashboardWindow";
import ShinyText from "./ShinyText";

export default function Hero() {
  const navigate = useNavigate();
  const location = useLocation();

  const { scrollYProgress } = useScroll({
    offset: ["start start", "end start"]
  });

  /* LOGO ANIMATION */
  const logoScale = useTransform(scrollYProgress, [0, 0.25], [1.4, 1]);
  const logoY = useTransform(scrollYProgress, [0, 0.25], ["0vh", "-10vh"]);

  /* NAVBAR GLASS */
  const navOpacity = useTransform(scrollYProgress, [0.04, 0.12], [0, 1]);
  const blur = useTransform(scrollYProgress, [0.04, 0.12], [6, 22]);
  const bgOpacity = useTransform(scrollYProgress, [0.04, 0.12], [0.15, 0.65]);

  const backdrop = useTransform(blur, v => `blur(${v}px)`);
  const bg = useTransform(bgOpacity, v => `rgba(255,255,255,${v})`);

  const goHome = () => {
    if (location.pathname !== "/") {
      navigate("/");
      return;
    }

    requestAnimationFrame(() => {
      document
        .getElementById("news-dashboard")
        ?.scrollIntoView({ behavior: "smooth" });
    });
  };

  return (
    <section className="relative min-h-[240vh] w-full bg-white overflow-hidden">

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
          rounded-full
          border border-white/40
          bg-white/50
          shadow-[0_12px_45px_rgba(0,0,0,0.18)]
          overflow-hidden
        "
      >
        {/* GLASS SHINE */}
        <div className="
          absolute inset-0
          bg-gradient-to-b
          from-white/80 via-white/35 to-transparent
          pointer-events-none
        " />

        <div className="relative grid grid-cols-3 items-center h-full px-8">

          {/* LEFT */}
          <nav className="flex gap-6">
            <button
              onClick={goHome}
              className="text-sm font-medium text-black/70 hover:text-black"
            >
              Home
            </button>

            <button
              onClick={() => navigate("/architecture")}
              className="text-sm font-medium text-black/70 hover:text-black"
            >
              About
            </button>

            <button
              onClick={() => navigate("/documentation")}
              className="text-sm font-medium text-black/70 hover:text-black"
            >
              Documentation
            </button>
          </nav>

          {/* CENTER */}
          <div className="flex justify-center">
            <span className="text-xl font-bold text-black">
              TazaKhabar
            </span>
          </div>

          {/* RIGHT */}
          <div className="flex justify-end">
            <button
              onClick={() => navigate("/mcp-server")}
              className="
                px-4 py-2 rounded-full
                text-sm font-semibold
                bg-black text-white
                hover:bg-black/80 transition
              "
            >
              MCP Server
            </button>
          </div>

        </div>
      </motion.div>

      {/* 🌌 BACKGROUND */}
      <div className="absolute inset-0 z-0 pointer-events-none">
        <Particles
          particleColors={["#000000"]}
          particleCount={900}
          speed={0.1}
          particleBaseSize={100}
          className="w-full h-full"
        />

        <GradualBlur
          target="parent"
          position="bottom"
          height="16rem"
          strength={3}
          divCount={7}
          exponential
          opacity={1}
        />
      </div>

      {/* 🔤 HERO */}
      <motion.div
        style={{ y: logoY, scale: logoScale }}
        className="
          relative z-20 h-screen
          flex flex-col items-center justify-center
          text-center
        "
      >
        <ShinyText
          text="TazaKhabar"
          speed={3}
          color="#111111"
          shineColor="#ffffff"
          spread={120}
          className="text-6xl md:text-7xl font-bold"
        />

        <p className="mt-2 text-lg md:text-xl font-bold tracking-wider text-black/75">
          Narrative Detection Platform
        </p>
      </motion.div>

      {/* 📰 CAROUSELS */}
      <div className="relative z-20 -mt-40 space-y-10">
        <HorizontalNewsCarousel direction="rtl" speed={90} />
        <HorizontalNewsCarousel direction="ltr" speed={90} />
      </div>

      {/* 🧠 DASHBOARD */}
      <NewsDashboardWindow />
    </section>
  );
}
