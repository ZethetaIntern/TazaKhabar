import { motion } from "motion/react";
import useSilverNews from "../hooks/useSilverNews";

export default function RollingHeadlines() {
  const { articles, loading, error } = useSilverNews();

  if (loading) {
    return (
      <div className="text-sm text-black/40">
        Loading silver market headlines…
      </div>
    );
  }

  if (error || !articles.length) {
    return (
      <div className="text-sm text-red-500">
        Unable to load headlines
      </div>
    );
  }

  return (
    <div className="relative h-24 overflow-hidden">
      <motion.div
        className="flex flex-col gap-6"
        animate={{ y: ["0%", "-100%"] }}
        transition={{
          duration: articles.length * 3,
          ease: "linear",
          repeat: Infinity
        }}
      >
        {/* Duplicate list for seamless loop */}
        {[...articles, ...articles].map((news, i) => (
          <div
            key={i}
            className="text-lg md:text-xl font-medium text-black dark:text-white text-center"
          >
            {news.title}
          </div>
        ))}
      </motion.div>
    </div>
  );
}
    