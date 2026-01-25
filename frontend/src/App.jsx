import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Routes, Route } from "react-router-dom";

import BlurText from "./components/BlurText";
import NavBar from "./components/NavBar"; // Import the NavBar
import Hero from "./components/Hero";
import NarrativeReveal from "./components/NarrativeReveal";
import ArchitectureFlow from "./components/ArchitectureFlow";

import Documentation from "./pages/Documentation";
import MCPServerGuide from "./pages/MCPServerGuide";

export default function App() {
  const [showIntro, setShowIntro] = useState(false);

  useEffect(() => {
    const hasSeenIntro = sessionStorage.getItem("hasSeenIntro");

    if (!hasSeenIntro) {
      setShowIntro(true);

      // ✅ HARD TIMEOUT — ALWAYS DISMISSES
      const t = setTimeout(() => {
        sessionStorage.setItem("hasSeenIntro", "true");
        setShowIntro(false);
      }, 2200); // match BlurText duration

      return () => clearTimeout(t);
    }
  }, []);

  return (
    <main className="w-full min-h-screen bg-white text-black relative">
      {/* 🧊 NAVBAR */}
      <NavBar /> {/* Always render the NavBar */}

      {/* 🚀 APP ALWAYS RENDERS */}
      <Routes>
        <Route
          path="/"
          element={
            <>
              <Hero />
              <NarrativeReveal />
              <ArchitectureFlow />
            </>
          }
        />
        <Route path="/documentation" element={<Documentation />} />
        <Route path="/mcp-server" element={<MCPServerGuide />} />
        <Route path="/architecture" element={<ArchitectureFlow />} />
      </Routes>

      {/* 🎬 INTRO OVERLAY (VISUAL ONLY) */}
      <AnimatePresence>
        {showIntro && (
          <motion.div
            key="intro"
            className="fixed inset-0 z-50 flex items-center justify-center bg-white"
            initial={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.6 }}
          >
            <BlurText
              text="Finding the story in the static..."
              animateBy="words"
              direction="top"
              delay={120}
              className="text-2xl md:text-4xl font-medium"
            />
          </motion.div>
        )}
      </AnimatePresence>
    </main>
  );
}