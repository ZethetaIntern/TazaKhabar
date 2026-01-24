import { motion } from "motion/react";

export default function NewsCard({ article }) {
  return (
    <motion.div
      whileHover={{ y: -6 }}
      className="
        min-w-[320px] max-w-[320px]
        rounded-2xl p-4
        bg-white/60 backdrop-blur-xl
        border border-black/10
        shadow-lg
        flex flex-col gap-3
      "
    >
      {article.urlToImage && (
        <img
          src={article.urlToImage}
          alt={article.title}
          className="h-40 w-full object-cover rounded-xl"
        />
      )}

      <h3 className="text-lg font-semibold leading-snug line-clamp-2">
        {article.title}
      </h3>

      <p className="text-sm text-black/60 line-clamp-3">
        {article.description}
      </p>

      <a
        href={article.url}
        target="_blank"
        rel="noreferrer"
        className="mt-auto text-sm font-medium text-blue-600 hover:underline"
      >
        Read more →
      </a>
    </motion.div>
  );
}
