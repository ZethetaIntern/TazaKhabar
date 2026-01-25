import { motion, useScroll, useTransform } from "motion/react";
import { useNavigate, useLocation } from "react-router-dom";

export default function NavBar() {
  const navigate = useNavigate();
  const location = useLocation();

  const isHome = location.pathname === "/";

  const { scrollYProgress } = useScroll({
    offset: ["start start", "end start"]
  });

  // ✅ Conditional behaviour
  const navOpacity = isHome
    ? useTransform(scrollYProgress, [0.04, 0.12], [0, 1])
    : 1;

  const blur = isHome
    ? useTransform(scrollYProgress, [0.04, 0.12], [6, 22])
    : "blur(18px)";

  const bg = isHome
    ? useTransform(scrollYProgress, [0.04, 0.12], [0.15, 0.65])
    : "rgba(255,255,255,0.65)";

  const goHome = () => {
    if (!isHome) {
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
    <motion.div
      style={{
        opacity: navOpacity,
        backdropFilter: blur,
        WebkitBackdropFilter: blur,
        backgroundColor: bg
      }}
      className="
        fixed top-4 left-1/2 -translate-x-1/2 z-40
        w-[95%] max-w-6xl h-16
        rounded-full
        border border-white/40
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
  );
}
