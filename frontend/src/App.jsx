import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import BlurText from "./components/BlurText";
import Hero from "./components/Hero";
// import NewsSection from "./components/NewsSection";
// import SilverNewsList from "./components/SilverNewsList";

export default function App() {
  const [showHero, setShowHero] = useState(false);

  return (
    <main className="w-full min-h-screen bg-white text-black">
      {/* Intro Loader */}
      <AnimatePresence>
        {!showHero && (
          <motion.div
            key="loader"
            className="fixed inset-0 z-50 flex items-center justify-center bg-white"
            exit={{ opacity: 0 }}
            transition={{ duration: 0.8 }}
          >
            <BlurText
              text="Finding the story in the static..."
              animateBy="words"
              direction="top"
              delay={120}
              className="text-2xl md:text-4xl font-medium"
              onAnimationComplete={() => {
                setTimeout(() => setShowHero(true), 400);
              }}
            />
          </motion.div>
        )}
      </AnimatePresence>

      {/* Main Content */}
      {showHero && (
        <motion.div
          key="content"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 1 }}
        >
          <Hero />
          {/* <NewsSection /> */}
          {/* <SilverNewsList/> */}
          
        </motion.div>
      )}
    </main>
  );
}
