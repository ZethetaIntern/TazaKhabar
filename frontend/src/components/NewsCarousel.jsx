import NewsCard from "./NewsCard";
import { motion } from "motion/react";

export default function NewsCarousel({ articles }) {
  return (
    <motion.div
      initial={{ opacity: 0, x: 80 }}
      whileInView={{ opacity: 1, x: 0 }}
      viewport={{ once: true }}
      transition={{ duration: 0.8, ease: "easeOut" }}
      className="
        flex gap-6
        overflow-x-auto
        scroll-smooth
        pb-6
        px-6
      "
      style={{ scrollbarWidth: "none" }}
    >
      {articles.map((article, index) => (
        <NewsCard key={index} article={article} />
      ))}
    </motion.div>
  );
}
